"""Qwen3-ASR wrapper: chunk transcription, language detection, and teacher-forced rescoring."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np
import torch

from .audio import ASR_SR
from .gpu import free_cuda
from .text import CJK_LANGUAGES, detect_script, units

ASR_MODEL = "Qwen/Qwen3-ASR-1.7B"


def torch_dtype(name: str) -> torch.dtype:
    return {"fp16": torch.float16, "bf16": torch.bfloat16, "fp32": torch.float32}[name]


@dataclass
class ChunkText:
    language: str
    text: str


class AsrEngine:
    def __init__(self, model: str = ASR_MODEL, dtype: str = "fp16", batch_size: int = 1, max_new_tokens: int = 1024):
        from qwen_asr import Qwen3ASRModel

        self.wrapper = Qwen3ASRModel.from_pretrained(
            model,
            dtype=torch_dtype(dtype),
            device_map="cuda:0" if torch.cuda.is_available() else "cpu",
            max_inference_batch_size=batch_size,
            max_new_tokens=max_new_tokens,
        )

    def close(self) -> None:
        del self.wrapper
        free_cuda()

    def transcribe(self, wavs: list[np.ndarray], language: str | None = None, context: str = "") -> list[ChunkText]:
        if not wavs:
            return []
        res = self.wrapper.transcribe(audio=[(w, ASR_SR) for w in wavs], language=language, context=context)
        return [ChunkText(r.language or "", r.text or "") for r in res]

    def detect_language(self, wavs: list[np.ndarray]) -> tuple[str, dict]:
        """Pick one song language from auto-detected chunk transcripts.

        Auto-detection on sung CJK with English hooks frequently reports "English" for a chunk
        and drops the CJK lyrics entirely, so CJK evidence wins over English: the text itself is
        also checked (kana => Japanese, Hangul => Korean), and English is chosen only when no
        chunk contains CJK text.
        """
        votes: Counter[str] = Counter()
        for r in self.transcribe(wavs):
            n = len(units(r.text))
            if not n:
                continue
            script = detect_script(r.text)
            lang = r.language
            if script == "ja":
                lang = "Japanese"
            elif script == "ko":
                lang = "Korean"
            elif script == "zh" and lang not in ("Chinese", "Cantonese"):
                lang = "Chinese"
            votes[lang] += n
        cjk = {k: v for k, v in votes.items() if k in CJK_LANGUAGES}
        pool = cjk or votes
        lang = max(pool, key=pool.get) if pool else "English"
        info: dict = {"votes": dict(votes)}
        if lang in ("Chinese", "Cantonese"):
            lang, info["chinese_variant"] = self._mandarin_or_cantonese(wavs)
        return lang, info

    def _mandarin_or_cantonese(self, wavs: list[np.ndarray]) -> tuple[str, dict]:
        """Auto-detection labels sung Cantonese as "Chinese" (Mandarin). Transcribe under both and
        keep the language whose own transcript the model is more confident in (mean token log-prob)."""
        tok = self.wrapper.processor.tokenizer
        conf = {}
        for lang in ("Chinese", "Cantonese"):
            lp = n = 0.0
            for w, r in zip(wavs, self.transcribe(wavs, language=lang)):
                if r.text.strip():
                    lp += self.score(w, [r.text], lang)[0]
                    n += len(tok(r.text)["input_ids"]) + 1
            conf[lang] = round(lp / n, 4) if n else float("-inf")
        return max(conf, key=conf.get), {"mean_token_logprob": conf}

    @torch.no_grad()
    def score(self, wav: np.ndarray, candidates: list[str], language: str, context: str = "") -> list[float]:
        """Total log-probability of each candidate transcript given the audio (teacher forcing).

        Requires a language: unforced, the model first emits a "language X" header, so plain
        text would be scored against the wrong position. Includes the end-of-turn token so a
        candidate that stops early or runs long is penalized.
        """
        if not language:
            raise ValueError("score() needs the song language")
        w = self.wrapper
        prompt = w._build_text_prompt(context=context, force_language=language)
        model = w.model
        base = w.processor(text=[prompt], audio=[wav], return_tensors="pt", padding=True)
        n_prompt = base["input_ids"].shape[1]
        out: list[float] = []
        for cand in candidates:
            inputs = w.processor(text=[prompt + cand + "<|im_end|>"], audio=[wav], return_tensors="pt", padding=True)
            inputs = inputs.to(model.device).to(model.dtype)
            logits = model.thinker(**inputs).logits[0].float()
            ids = inputs["input_ids"][0]
            logp = torch.log_softmax(logits[n_prompt - 1 : -1], dim=-1)
            target = ids[n_prompt:]
            out.append(float(logp.gather(1, target[:, None]).sum()))
        return out
