"""Pipeline orchestration with on-disk caching of expensive stages.

Pipelines (audio used for ASR -> how transcripts are combined -> audio used for alignment):
  raw                 mix        -> ASR                                   -> align on mix
  melband             MelBand vocals -> ASR                               -> align on vocals
  bsroformer          BS-RoFormer vocals -> ASR                           -> align on vocals
  hybrid-melband      ASR(mix) + ASR(MelBand vocals) -> resolve           -> align on vocals
  hybrid-bsroformer   ASR(mix) + ASR(BS vocals) -> resolve                -> align on vocals
  hybrid-mel-bs       ASR(MelBand vocals) + ASR(BS vocals) -> resolve     -> align on MelBand vocals
  lyrics              existing lyrics                                     -> align (mix or vocals)
  lyrics+asr          existing lyrics anchored/filled with ASR(vocals)    -> align on vocals

Memory plan for 8 GB: separation runs first and releases its model; ASR (1.7B) and the
aligner (0.6B) are then loaded together (~4.6 GB fp16 weights). An Ollama LLM, if local,
should run only after `Models.release()` (see llm.py).
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import resolve as rs
from .aligner import AlignerEngine, align_iterative, estimate_from_activity, flag_order
from .asr import AsrEngine
from .audio import load_audio, segment
from .chunking import plan_chunks, stitch
from .evaluate import conflict_oracle, decision_accuracy, text_metrics, timing_metrics
from .gpu import Profiler, cap_vram, free_cuda
from .lyrics import TimedLine, anchor, fill_repeats, lines_to_tokens
from .output import segment_lines, write_outputs
from .separation import SEPARATORS, file_digest, separate_vocals
from .text import Token, render, tokenize
from .vad import activity

SINGLE = ("raw", "melband", "bsroformer")
# hybrid-<sep>: A = ASR(mix), B = ASR(<sep> vocals). hybrid-mel-bs: A = MelBand, B = BS-RoFormer.
HYBRID = ("hybrid-melband", "hybrid-bsroformer", "hybrid-mel-bs")
HYBRID_SOURCES = {
    "hybrid-melband": ("raw", "melband"),
    "hybrid-bsroformer": ("raw", "bsroformer"),
    "hybrid-mel-bs": ("melband", "bsroformer"),
}
RESOLVERS = ("prefer-a", "prefer-b", "repetition", "acoustic", "llm", "acoustic+llm")
CACHE_VERSION = 5


@dataclass
class Config:
    cache_dir: Path = Path(".cache")
    model_dir: Path = Path(".cache/models")
    dtype: str = "fp16"
    asr_model: str = "qwen"  # "qwen" (Qwen3-ASR-1.7B) or a key of whisper.WHISPER_MODELS
    vram_gb: float | None = 8.0
    language: str | None = None
    chunk_strategy: str = "overlap"
    chunk_sec: float = 30.0
    overlap_sec: float = 10.0
    resolver: str = "acoustic"
    resolver_margin: float = 2.0
    align_win: float = 30.0
    align_hop: float = 15.0
    lyrics_passes: int = 3
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:9b"
    ollama_keep_alive: str = "5m"
    word_level_lrc: bool = True


def tokens_to_json(tokens: list[Token]) -> list[dict]:
    return [{"t": t.text, "s": t.start, "e": t.end, "sp": t.space_before, "br": t.break_before, "f": list(t.flags)} for t in tokens]


def tokens_from_json(data: list[dict]) -> list[Token]:
    return [Token(d["t"], d["s"], d["e"], d["sp"], d["br"], tuple(d["f"])) for d in data]


class Models:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._asr: AsrEngine | None = None
        self._whisper = None
        self._aligner: AlignerEngine | None = None

    @property
    def asr(self) -> AsrEngine:
        if self._asr is None:
            self._asr = AsrEngine(dtype=self.cfg.dtype, max_new_tokens=2048 if self.cfg.chunk_strategy == "full" else 1024)
        return self._asr

    @property
    def transcriber(self):
        """Engine that produces hypothesis text: Qwen3-ASR, or Whisper when configured.
        Language ID and acoustic rescoring always use Qwen3-ASR (`asr`)."""
        if self.cfg.asr_model == "qwen":
            return self.asr
        if self._whisper is None:
            from .whisper import WhisperEngine

            self._whisper = WhisperEngine(self.cfg.asr_model, dtype=self.cfg.dtype)
        return self._whisper

    @property
    def aligner(self) -> AlignerEngine:
        if self._aligner is None:
            self._aligner = AlignerEngine(dtype=self.cfg.dtype)
        return self._aligner

    def release(self) -> None:
        if self._asr is not None:
            self._asr.close()
            self._asr = None
        if self._whisper is not None:
            self._whisper.close()
            self._whisper = None
        if self._aligner is not None:
            self._aligner.close()
            self._aligner = None
        free_cuda()


@dataclass
class Song:
    path: Path
    digest: str
    meta: dict
    duration: float
    _audio: dict = field(default_factory=dict)


def probe_meta(path: Path) -> tuple[dict, float]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    fmt = json.loads(out)["format"]
    tags = {k.lower(): v for k, v in fmt.get("tags", {}).items()}
    return {k: tags.get(k) for k in ("title", "artist", "album")}, float(fmt["duration"])


class Runner:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        cap_vram(cfg.vram_gb)
        self.models = Models(cfg)
        self.prof = Profiler()
        (cfg.cache_dir / "hyp").mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ inputs
    def song(self, path: str | Path) -> Song:
        p = Path(path)
        meta, dur = probe_meta(p)
        return Song(p, file_digest(p), meta, dur)

    def audio(self, song: Song, variant: str) -> np.ndarray:
        if variant not in song._audio:
            if variant == "raw":
                src = song.path
            else:
                cached = (self.cfg.cache_dir / "stems" / song.digest).glob(f"{Path(SEPARATORS[variant]).stem}.vocals.wav")
                if not any(cached):
                    self.models.release()  # separation needs the VRAM
                with self.prof.stage(f"separate:{variant}"):
                    src = separate_vocals(song.path, variant, self.cfg.cache_dir, self.cfg.model_dir)
            song._audio[variant] = load_audio(src)
        return song._audio[variant]

    def language(self, song: Song) -> str:
        if self.cfg.language:
            return self.cfg.language
        f = self.cfg.cache_dir / "hyp" / f"{song.digest}.lang.json"
        if f.exists():
            return json.loads(f.read_text())["language"]
        wav = self.audio(song, "melband")
        chunks = plan_chunks(wav, "fixed", 30.0)
        with self.prof.stage("language-id"):
            lang, evidence = self.models.asr.detect_language([segment(wav, c.start, c.end) for c in chunks])
        f.write_text(json.dumps({"language": lang, **evidence}, ensure_ascii=False))
        return lang

    # ------------------------------------------------------------------ ASR hypothesis
    def hypothesis(self, song: Song, variant: str, strategy: str | None = None) -> dict:
        """ASR + per-chunk alignment for one audio variant. Cached."""
        cfg = self.cfg
        strategy = strategy or cfg.chunk_strategy
        lang = self.language(song)
        key = f"{song.digest}.{variant}.{strategy}.{cfg.chunk_sec:g}.{cfg.overlap_sec:g}.{cfg.dtype}.{lang}.v{CACHE_VERSION}"
        if cfg.asr_model != "qwen":
            key += f".{cfg.asr_model}"
        f = cfg.cache_dir / "hyp" / f"{key}.json"
        if f.exists():
            data = json.loads(f.read_text())
            data["tokens"] = tokens_from_json(data["tokens"])
            return data
        wav = self.audio(song, variant)
        chunks = plan_chunks(wav, strategy, cfg.chunk_sec, cfg.overlap_sec)
        wavs = [segment(wav, c.start, c.end) for c in chunks]
        t0 = time.perf_counter()
        with self.prof.stage(f"asr:{cfg.asr_model}:{variant}:{strategy}"):
            texts = self.models.transcriber.transcribe(wavs, language=lang)
        asr_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        with self.prof.stage(f"align-chunks:{variant}:{strategy}"):
            if strategy == "full":
                # No chunk times: place the text by vocal activity, then refine iteratively.
                lines = segment_lines(tokenize(texts[0].text))  # splits long untimed text by length
                prior = estimate_from_activity(lines, activity(wav))
                align_iterative(self.models.aligner, wav, lines, prior, cfg.lyrics_passes, cfg.align_win, cfg.align_hop)
                tokens, report = [t for line in lines for t in line], []
            else:
                per_chunk = []
                for c, w, r in zip(chunks, wavs, texts):
                    toks = tokenize(r.text)
                    lines = _lines_from_breaks(toks)
                    self.models.aligner.align_window(w, c.start, lines)
                    per_chunk.append([t for line in lines for t in line])
                tokens, report = stitch(chunks, per_chunk)
        align_s = time.perf_counter() - t0
        data = {
            "variant": variant,
            "strategy": strategy,
            "asr_model": cfg.asr_model,
            "language": lang,
            "chunks": [asdict(c) for c in chunks],
            "chunk_texts": [r.text for r in texts],
            "chunk_languages": [r.language for r in texts],
            "stitch": report,
            "seconds": {"asr": round(asr_s, 2), "align": round(align_s, 2)},
            "text": render(tokens),
            "tokens": tokens_to_json(tokens),
        }
        f.write_text(json.dumps(data, ensure_ascii=False))
        data["tokens"] = tokens
        return data

    # ------------------------------------------------------------------ final alignment
    def final_align(
        self, wav: np.ndarray, lines: list[list[Token]], stage: str, prior: list[tuple[float, float]] | None = None, passes: int = 1
    ) -> list[list[Token]]:
        """Overlapping-window alignment from approximate times (or `prior`); flags lines out of order."""
        with self.prof.stage(stage):
            align_iterative(self.models.aligner, wav, lines, prior, passes, self.cfg.align_win, self.cfg.align_hop)
            flag_order(lines)
        return lines

    # ------------------------------------------------------------------ pipelines
    def run(
        self, song: Song, pipeline: str, resolver: str | None = None, lyrics: list[TimedLine] | None = None, align_on: str | None = None
    ) -> dict:
        cfg = self.cfg
        resolver = resolver or cfg.resolver
        info: dict = {"pipeline": pipeline, "language": self.language(song)}
        lang = info["language"]

        if pipeline in SINGLE:
            hyp = self.hypothesis(song, pipeline)
            tokens = [Token(t.text, t.start, t.end, t.space_before, t.break_before, t.flags) for t in hyp["tokens"]]
            lines = segment_lines(tokens)
            lines = self.final_align(self.audio(song, pipeline), lines, f"final-align:{pipeline}")
            info["asr_text"] = hyp["text"]

        elif pipeline in HYBRID:
            src_a, src_b = HYBRID_SOURCES[pipeline]
            a, b = self.hypothesis(song, src_a), self.hypothesis(song, src_b)
            d = rs.diff(a["tokens"], b["tokens"])
            info["resolver"] = resolver
            # Acoustic evidence is decided on separated vocals only (the mix is recorded, not used).
            stems = [v for v in (src_a, src_b) if v != "raw"]
            with self.prof.stage(f"resolve:{resolver}"):
                self._resolve(d, resolver, song, stems, lang)
            info["agreement"] = round(d.agreement(), 3)
            info["conflicts"] = [c.to_dict() for c in d.conflicts]
            info["_diff"] = d
            info["hypotheses"] = {"a": {"audio": src_a, "text": a["text"]}, "b": {"audio": src_b, "text": b["text"]}}
            tokens = rs.apply(d, fallback="b")
            lines = segment_lines(tokens)
            lines = self.final_align(self.audio(song, stems[0]), lines, f"final-align:{pipeline}")

        elif pipeline in ("lyrics", "lyrics+asr"):
            if not lyrics:
                raise ValueError(f"{pipeline} requires existing lyrics")
            align_on = align_on or ("melband" if pipeline == "lyrics+asr" else "raw")
            lines = lines_to_tokens(lyrics)
            wav = self.audio(song, align_on)
            info["align_on"] = align_on
            if pipeline == "lyrics":
                # No ASR: spread lines over the alignment audio's own activity, then iterate.
                prior = estimate_from_activity(lines, activity(wav))
                lines = self.final_align(wav, lines, f"align-lyrics:{align_on}", prior, cfg.lyrics_passes)
            else:
                hyp = self.hypothesis(song, "melband")
                info["anchor"] = anchor(lines, hyp["tokens"])
                spans = info["anchor"].pop("unmatched_asr_spans")
                lines, info["fill"] = fill_repeats(lines, hyp["tokens"], spans)
                lines = self.final_align(wav, lines, f"final-align:{pipeline}", passes=2)
        else:
            raise ValueError(f"unknown pipeline {pipeline!r}")

        info["text"] = "\n".join(render(line) for line in lines)
        info["lines"] = lines
        return info

    def _resolve(self, d: rs.Diff, resolver: str, song: Song, stems: list[str], lang: str) -> None:
        if resolver == "prefer-a":
            rs.resolve_prefer(d, "a")
        elif resolver == "prefer-b":
            rs.resolve_prefer(d, "b")
        elif resolver == "repetition":
            rs.resolve_repetition(d)
        elif resolver in ("acoustic", "acoustic+llm"):
            audios = [(v, self.audio(song, v)) for v in stems] + [("raw", self.audio(song, "raw"))]
            if resolver == "acoustic":
                rs.resolve_acoustic(d, self.models.asr, audios, lang, self.cfg.resolver_margin, decide_on=stems)
            else:
                rs.resolve_acoustic_llm(d, self.models.asr, audios, self._llm(), lang, self.cfg.resolver_margin, decide_on=stems)
        elif resolver == "llm":
            rs.resolve_llm(d, self._llm(), lang)
        else:
            raise ValueError(f"unknown resolver {resolver!r}")

    def _llm(self):
        from .llm import OllamaResolver

        return OllamaResolver(self.cfg.ollama_url, self.cfg.ollama_model, self.cfg.ollama_keep_alive)

    # ------------------------------------------------------------------ outputs
    def write(self, song: Song, info: dict, out_base: Path, ref: list[TimedLine] | None = None) -> dict:
        lines = info.pop("lines")
        d = info.pop("_diff", None)
        if ref and d is not None:
            ref_text = "\n".join(r.text for r in ref)
            oracle = conflict_oracle(d, ref_text, info["language"])
            info["decisions"] = decision_accuracy(d, oracle)
            for c in info["conflicts"]:
                c["oracle"] = oracle[c["id"]]
        if ref:
            ref_text = "\n".join(r.text for r in ref)
            tokens = [t for line in lines for t in line]
            info["metrics"] = {
                "text": text_metrics(ref_text, info["text"], info["language"]),
                "timing": timing_metrics(ref, tokens, info["language"]),
            }
        meta = {**song.meta, "source": song.path.name, "duration": round(song.duration, 3), **info, "config": _cfg_dict(self.cfg)}
        meta.pop("text", None)
        write_outputs(out_base, lines, meta, self.cfg.word_level_lrc)
        return info


def _lines_from_breaks(tokens: list[Token]) -> list[list[Token]]:
    lines: list[list[Token]] = []
    for t in tokens:
        if not lines or t.break_before:
            lines.append([])
        lines[-1].append(t)
    return lines


def _cfg_dict(cfg: Config) -> dict:
    d = asdict(cfg)
    return {k: (str(v) if isinstance(v, Path) else v) for k, v in d.items()}
