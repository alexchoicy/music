"""Whisper ASR baseline (Hugging Face transformers), interchangeable with Qwen3-ASR for transcription.

Only `transcribe` is provided: language ID and acoustic rescoring stay on Qwen3-ASR, and
timestamps still come from Qwen3-ForcedAligner, so a Whisper run differs from a Qwen run only
in the recognized text. Chunks longer than Whisper's 30 s window are handled by the
transformers pipeline's own 30 s chunking.
"""

from __future__ import annotations

import numpy as np
import torch

from .asr import ChunkText, torch_dtype
from .audio import ASR_SR
from .gpu import free_cuda

WHISPER_MODELS = {
    "whisper-large-v3": "openai/whisper-large-v3",
    "whisper-large-v3-turbo": "openai/whisper-large-v3-turbo",
}

# Qwen3-ASR language names -> Whisper language names.
_LANG = {
    "Chinese": "chinese",
    "Cantonese": "cantonese",
    "English": "english",
    "Japanese": "japanese",
    "Korean": "korean",
}


class WhisperEngine:
    def __init__(self, name: str = "whisper-large-v3", dtype: str = "fp16", num_beams: int = 5):
        from transformers import pipeline

        self.name = name
        self.num_beams = num_beams
        self.pipe = pipeline(
            "automatic-speech-recognition",
            model=WHISPER_MODELS[name],
            torch_dtype=torch_dtype(dtype),
            device="cuda:0" if torch.cuda.is_available() else "cpu",
        )

    def close(self) -> None:
        del self.pipe
        free_cuda()

    def transcribe(self, wavs: list[np.ndarray], language: str | None = None, context: str = "") -> list[ChunkText]:
        kwargs: dict = {"task": "transcribe", "num_beams": self.num_beams}
        if language:
            kwargs["language"] = _LANG.get(language, language.lower())
        out = []
        for w in wavs:
            r = self.pipe(
                {"raw": w.astype(np.float32), "sampling_rate": ASR_SR},
                chunk_length_s=30,
                batch_size=1,
                generate_kwargs=kwargs,
            )
            out.append(ChunkText(language or "", r["text"].strip()))
        return out
