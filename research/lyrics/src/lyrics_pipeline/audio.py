"""Audio decoding via ffmpeg (handles FLAC/96 kHz/any container)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

ASR_SR = 16000


def load_audio(path: str | Path, sr: int = ASR_SR, mono: bool = True) -> np.ndarray:
    """Decode to float32 in [-1, 1]. Mono returns shape (n,), stereo (n, 2)."""
    channels = 1 if mono else 2
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(path),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "-ac",
        str(channels),
        "-ar",
        str(sr),
        "-",
    ]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    wav = np.frombuffer(raw, dtype=np.float32).copy()
    return wav if mono else wav.reshape(-1, 2)


def to_wav(src: str | Path, dst: str | Path, sr: int = 44100) -> Path:
    """Transcode to 16-bit stereo WAV (input format for the separation models)."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-ac", "2", "-ar", str(sr), "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )
    return dst


def segment(wav: np.ndarray, start: float, end: float, sr: int = ASR_SR) -> np.ndarray:
    a = max(0, int(round(start * sr)))
    b = min(len(wav), int(round(end * sr)))
    return wav[a:b]
