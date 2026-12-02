"""Command line interface.

lyrics transcribe SONG [--pipeline P] [--resolver R] [--lyrics FILE] [--ref FILE] [-o DIR]
lyrics experiment [--test-dir DIR] [--refs DIR] [-o DIR] [--no-llm]
lyrics align-study SONG --ref REF.lrc [-o DIR]
lyrics eval HYP.json REF.(lrc|txt) [--language L]
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

from .gpu import Profiler
from .pipeline import HYBRID, RESOLVERS, SINGLE, Config, Runner

AUDIO_EXT = {".flac", ".mp3", ".wav", ".m4a", ".ogg", ".opus"}


def _config(a: argparse.Namespace) -> Config:
    return Config(
        cache_dir=Path(a.cache_dir),
        model_dir=Path(a.cache_dir) / "models",
        dtype=a.dtype,
        asr_model=a.asr,
        vram_gb=a.vram_gb or None,
        language=a.language,
        chunk_strategy=a.chunk_strategy,
        chunk_sec=a.chunk_sec,
        overlap_sec=a.overlap_sec,
        ollama_url=a.ollama_url,
        ollama_model=a.ollama_model,
        ollama_keep_alive=a.ollama_keep_alive,
        word_level_lrc=not a.line_level,
    )


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--cache-dir", default=".cache")
    p.add_argument(
        "--dtype", choices=["fp16", "bf16", "fp32"], default="fp16", help="fp16 by default: Turing GPUs (RTX 20xx) have no native bf16"
    )
    p.add_argument(
        "--asr",
        choices=["qwen", "whisper-large-v3", "whisper-large-v3-turbo"],
        default="qwen",
        help="ASR for hypothesis text (language ID, rescoring and alignment stay on Qwen3)",
    )
    p.add_argument("--vram-gb", type=float, default=8.0, help="cap this process's PyTorch VRAM (0 = no cap)")
    p.add_argument("--language", help="force song language (e.g. Japanese, Cantonese, Chinese, Korean, English)")
    p.add_argument("--chunk-strategy", choices=["overlap", "fixed", "full"], default="overlap")
    p.add_argument("--chunk-sec", type=float, default=30.0)
    p.add_argument("--overlap-sec", type=float, default=10.0)
    p.add_argument("--ollama-url", default=Config.ollama_url)
    p.add_argument("--ollama-model", default="qwen3.5:9b")
    p.add_argument("--ollama-keep-alive", default="5m", help="use 0 when Ollama shares the GPU")
    p.add_argument("--line-level", action="store_true", help="write plain line-level LRC (no <word> times)")


def slug(path: Path) -> str:
    return re.sub(r"[^\w\-]+", "_", path.stem).strip("_")


def find_ref(refs: Path | None, song: Path) -> Path | None:
    if not refs:
        return None
    for ext in (".lrc", ".txt"):
        for name in (song.stem, slug(song)):
            p = refs / f"{name}{ext}"
            if p.exists():
                return p
    return None


def cmd_transcribe(a: argparse.Namespace) -> None:
    from .lyrics import TimedLine, parse_lyrics

    runner = Runner(_config(a))
    song = runner.song(a.audio)
    lyrics = [TimedLine(None, x.text) for x in parse_lyrics(a.lyrics)] if a.lyrics else None
    ref = parse_lyrics(a.ref) if a.ref else None
    info = runner.run(song, a.pipeline, a.resolver, lyrics=lyrics, align_on=a.align_on)
    name = a.pipeline + (f".{a.resolver}" if a.pipeline in HYBRID else "")
    out = Path(a.out) / slug(song.path) / name
    info = runner.write(song, info, out, ref)
    print(f"wrote {out}.lrc/.txt/.json")
    if "metrics" in info:
        print(json.dumps(info["metrics"], ensure_ascii=False, indent=1))
    print(json.dumps(runner.prof.to_dict(), indent=1))


def cmd_eval(a: argparse.Namespace) -> None:
    from .evaluate import text_metrics, timing_metrics
    from .lyrics import parse_lyrics
    from .text import Token

    doc = json.loads(Path(a.hyp).read_text())
    ref = parse_lyrics(a.ref)
    lang = a.language or doc.get("language")
    hyp_text = "\n".join(line["text"] for line in doc["lines"])
    tokens = [Token(t["text"], t["start"], t["end"]) for line in doc["lines"] for t in line["tokens"]]
    print(
        json.dumps(
            {"text": text_metrics("\n".join(r.text for r in ref), hyp_text, lang), "timing": timing_metrics(ref, tokens, lang)},
            ensure_ascii=False,
            indent=1,
        )
    )


def cmd_align_study(a: argparse.Namespace) -> None:
    """Forced-aligner diagnostics on one song with a time-synced reference (.lrc).

    Uses the reference text, so it isolates alignment from ASR errors. "oracle" rows take line
    windows from the reference times; "lyrics-only" rows start from vocal activity alone.
    """
    from .aligner import align_iterative, align_overlapping, estimate_from_activity
    from .audio import segment
    from .evaluate import timing_metrics
    from .lyrics import lines_to_tokens, parse_lyrics
    from .vad import activity

    runner = Runner(_config(a))
    song = runner.song(a.audio)
    ref = parse_lyrics(a.ref)
    if not all(r.time is not None for r in ref):
        raise SystemExit("align-study needs a time-synced .lrc reference")
    lang = runner.language(song)
    keys = ("evaluated", "median_abs", "mean_abs", "mean_signed", "within_0.3s", "within_0.5s", "within_1.0s")
    rows = []

    def oracle_lines():
        lines = lines_to_tokens(ref)
        for i, (line, r) in enumerate(zip(lines, ref)):
            nxt = ref[i + 1].time if i + 1 < len(ref) else r.time + 4
            line[0].start, line[-1].end = r.time, min(nxt, r.time + 8)
        return lines

    def record(audio, method, lines):
        m = timing_metrics(ref, [t for line in lines for t in line], lang) or {}
        rows.append({"audio": audio, "method": method, **{k: m.get(k) for k in keys}})
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)

    fa = runner.models.aligner
    for variant in a.audios:
        wav = runner.audio(song, variant)
        dur = len(wav) / 16000
        for win in a.windows:  # contiguous non-overlapping windows grouped by reference time
            lines = oracle_lines()
            groups, cur = [], []
            for i, r in enumerate(ref):
                if cur and r.time + 4 - ref[cur[0]].time > win:
                    groups.append(cur)
                    cur = []
                cur.append(i)
            groups.append(cur)
            for gi, g in enumerate(groups):
                s = 0.0 if gi == 0 else max(0.0, ref[g[0]].time - 1.5)
                e = dur if gi == len(groups) - 1 else min(dur, ref[groups[gi + 1][0]].time + 1.5)
                for i in g:
                    for t in lines[i]:
                        t.start = t.end = None
                fa.align_window(segment(wav, s, e), s, [lines[i] for i in g])
            record(variant, f"oracle contiguous {win:g}s", lines)
        lines = oracle_lines()
        align_overlapping(fa, wav, lines, runner.cfg.align_win, runner.cfg.align_hop)
        record(variant, f"oracle overlapping {runner.cfg.align_win:g}/{runner.cfg.align_hop:g}s", lines)
        lines = lines_to_tokens(ref)
        prior = estimate_from_activity(lines, activity(wav))
        for passes in (1, 2, 3):
            ls = lines_to_tokens(ref)
            align_iterative(fa, wav, ls, prior, passes, runner.cfg.align_win, runner.cfg.align_hop)
            record(variant, f"lyrics-only activity prior, {passes} pass(es)", ls)
    out = Path(a.out) / slug(song.path) / "align-study.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print(out)


def cmd_experiment(a: argparse.Namespace) -> None:
    from .evaluate import text_metrics, timing_metrics
    from .lyrics import TimedLine, parse_lyrics

    cfg = _config(a)
    runner = Runner(cfg)
    out_root = Path(a.out)
    songs = sorted(p for p in Path(a.test_dir).iterdir() if p.suffix.lower() in AUDIO_EXT)
    if a.songs:
        songs = [s for s in songs if any(k in s.name for k in a.songs)]
    resolvers = [r for r in RESOLVERS if not (a.no_llm and "llm" in r)]
    summary = []
    for path in songs:
        logging.info("=== %s", path.name)
        runner.prof = Profiler()
        song = runner.song(path)
        ref_path = find_ref(Path(a.refs) if a.refs else None, path)
        ref = parse_lyrics(ref_path) if ref_path else None
        row: dict = {
            "song": path.name,
            "duration": round(song.duration, 1),
            "reference": ref_path.name if ref_path else None,
            "asr_model": cfg.asr_model,
        }
        for v in ("melband", "bsroformer"):
            runner.audio(song, v)
        row["language"] = runner.language(song)
        d = out_root / slug(path)

        # 1) chunking study: ASR text accuracy and chunk-level timing per strategy and audio
        chunk_rows = []
        for variant in a.chunk_variants:
            for strategy in a.chunk_strategies:
                hyp = runner.hypothesis(song, variant, strategy)
                r = {
                    "variant": variant,
                    "strategy": strategy,
                    "seconds": hyp["seconds"],
                    "stitch_fallbacks": sum(1 for b in hyp["stitch"] if b["method"] != "anchor"),
                }
                if ref:
                    r["text"] = text_metrics("\n".join(x.text for x in ref), hyp["text"], row["language"])
                    r["timing"] = timing_metrics(ref, hyp["tokens"], row["language"])
                chunk_rows.append(r)
        row["chunking"] = chunk_rows

        # 2) pipelines
        runs = [(p, None) for p in SINGLE] + [(h, r) for h in HYBRID for r in resolvers]
        if ref:
            plain = [TimedLine(None, x.text) for x in ref]
            runs += [("lyrics", "raw"), ("lyrics", "melband"), ("lyrics+asr", "melband")]
        results = []
        for pipeline, extra in runs:
            name = pipeline + (f".{extra}" if extra else "")
            logging.info("--- %s", name)
            try:
                if pipeline.startswith("lyrics"):
                    info = runner.run(song, pipeline, lyrics=plain, align_on=extra)
                else:
                    info = runner.run(song, pipeline, resolver=extra)
                info = runner.write(song, info, d / name, ref)
            except Exception as e:  # keep the matrix going; record the failure
                logging.exception("%s failed", name)
                results.append({"run": name, "error": repr(e)})
                continue
            res = {"run": name, "metrics": info.get("metrics")}
            if "conflicts" in info:
                res["conflicts"] = len(info["conflicts"])
                res["uncertain"] = sum(c["uncertain"] for c in info["conflicts"])
                res["agreement"] = info["agreement"]
                res["decisions"] = info.get("decisions")
            if "anchor" in info:
                res["anchor"] = info["anchor"]
                res["fill"] = [{k: v for k, v in f.items() if k != "asr_text"} for f in info["fill"]]
            results.append(res)
        row["pipelines"] = results
        row["profile"] = runner.prof.to_dict()
        summary.append(row)
        (out_root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    runner.models.release()
    (out_root / "summary.md").write_text(render_summary(summary), encoding="utf-8")
    print(out_root / "summary.md")


def _pct(x) -> str:
    return "–" if x is None else f"{100 * x:.1f}%"


def render_summary(summary: list[dict]) -> str:
    md = ["# Lyrics pipeline experiment\n"]
    for row in summary:
        md.append(
            f"## {row['song']} ({row['language']}, {row['duration']} s, ASR: {row.get('asr_model', 'qwen')}, "
            f"ref: {row['reference'] or 'none'})\n"
        )
        md.append("### ASR chunking (text vs reference)\n")
        md.append("| audio | strategy | MER | JA reading CER | line-start median abs err | ≤0.5 s | ASR s | stitch fallbacks |")
        md.append("|---|---|---|---|---|---|---|---|")
        for r in row["chunking"]:
            t = r.get("text") or {}
            tm = r.get("timing") or {}
            md.append(
                f"| {r['variant']} | {r['strategy']} | {_pct(t.get('mer', {}).get('rate'))} | "
                f"{_pct(t.get('reading_cer', {}).get('rate')) if 'reading_cer' in t else '–'} | "
                f"{tm.get('median_abs', '–')} | {_pct(tm.get('within_0.5s'))} | {r['seconds']['asr']} | {r['stitch_fallbacks']} |"
            )
        md.append("\n### Pipelines\n")
        md.append(
            "| run | MER | JA reading CER | conflicts (uncertain) | decision acc. (confident) | line-start median abs err | ≤0.5 s | coverage |"
        )
        md.append("|---|---|---|---|---|---|---|---|")
        for r in row["pipelines"]:
            if "error" in r:
                md.append(f"| {r['run']} | error: {r['error'][:80]} | | | | | | |")
                continue
            m = r.get("metrics") or {}
            t, tm = m.get("text") or {}, m.get("timing") or {}
            text_mer = "(ref is input)" if r["run"].startswith("lyrics") else _pct(t.get("mer", {}).get("rate"))
            conf = f"{r['conflicts']} ({r['uncertain']})" if "conflicts" in r else ""
            dec = r.get("decisions") or {}
            dacc = f"{_pct(dec.get('accuracy'))} ({_pct(dec.get('confident_accuracy'))}) of {dec.get('decisive')}" if dec else ""
            md.append(
                f"| {r['run']} | {text_mer} | {_pct(t.get('reading_cer', {}).get('rate')) if 'reading_cer' in t and not r['run'].startswith('lyrics') else '–'} | "
                f"{conf} | {dacc} | {tm.get('median_abs', '–')} | {_pct(tm.get('within_0.5s'))} | {_pct(tm.get('coverage'))} |"
            )
        prof = row["profile"]
        md.append(
            f"\nPeak VRAM (PyTorch allocated): {prof['peak_allocated_gb']} GB; reserved {prof['peak_reserved_gb']} GB; "
            f"stage time total {prof['total_seconds']} s\n"
        )
        md.append("| stage | seconds | peak alloc GB |\n|---|---|---|")
        for s in prof["stages"]:
            md.append(f"| {s['name']} | {s['seconds']} | {s['peak_allocated_gb']} |")
        md.append("")
    return "\n".join(md) + "\n"


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("httpx", "transformers", "audio_separator", "nagisa"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    ap = argparse.ArgumentParser(prog="lyrics")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("transcribe", help="run one pipeline on one song")
    t.add_argument("audio")
    t.add_argument("--pipeline", default="hybrid-mel-bs", choices=[*SINGLE, *HYBRID, "lyrics", "lyrics+asr"])
    t.add_argument("--resolver", default="acoustic", choices=RESOLVERS)
    t.add_argument("--lyrics", help="existing lyrics (.txt/.lrc) for lyrics pipelines")
    t.add_argument("--align-on", choices=["raw", "melband", "bsroformer"], help="audio for lyrics alignment")
    t.add_argument("--ref", help="reference lyrics to score against")
    t.add_argument("-o", "--out", default="results")
    _common(t)
    t.set_defaults(func=cmd_transcribe)

    e = sub.add_parser("experiment", help="run the full comparison matrix over a folder of songs")
    e.add_argument("--test-dir", default="../../Test")
    e.add_argument("--refs", default="refs", help="folder of <song stem>.lrc/.txt references")
    e.add_argument("-o", "--out", default="results")
    e.add_argument("--songs", nargs="*", help="substring filters on file names")
    e.add_argument("--no-llm", action="store_true")
    e.add_argument("--chunk-variants", nargs="*", default=["raw", "melband", "bsroformer"])
    e.add_argument("--chunk-strategies", nargs="*", default=["full", "fixed", "overlap"])
    _common(e)
    e.set_defaults(func=cmd_experiment)

    s = sub.add_parser("align-study", help="aligner diagnostics against a time-synced reference .lrc")
    s.add_argument("audio")
    s.add_argument("--ref", required=True)
    s.add_argument("--audios", nargs="*", default=["melband", "bsroformer", "raw"])
    s.add_argument("--windows", nargs="*", type=float, default=[20, 30, 60, 120, 170])
    s.add_argument("-o", "--out", default="results")
    _common(s)
    s.set_defaults(func=cmd_align_study)

    v = sub.add_parser("eval", help="score an output .json against reference lyrics")
    v.add_argument("hyp")
    v.add_argument("ref")
    v.add_argument("--language")
    v.set_defaults(func=cmd_eval)

    a = ap.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    sys.exit(main())
