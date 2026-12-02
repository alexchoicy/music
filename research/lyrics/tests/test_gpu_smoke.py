"""End-to-end smoke test on real audio (needs CUDA, downloaded models, and ../../Test)."""

from pathlib import Path

import pytest
import torch

TEST_DIR = Path(__file__).resolve().parents[3] / "Test"
pytestmark = [
    pytest.mark.gpu,
    pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required"),
    pytest.mark.skipif(not any(TEST_DIR.glob("*.flac")), reason="no test audio"),
]


def test_asr_and_align_on_real_clip():
    from lyrics_pipeline.aligner import AlignerEngine
    from lyrics_pipeline.asr import AsrEngine
    from lyrics_pipeline.audio import load_audio, segment
    from lyrics_pipeline.gpu import cap_vram
    from lyrics_pipeline.text import tokenize

    cap_vram(8)
    song = sorted(TEST_DIR.glob("*.flac"))[0]
    clip = segment(load_audio(song), 30, 60)
    asr = AsrEngine()
    lang, _ = asr.detect_language([clip])
    text = asr.transcribe([clip], language=lang)[0].text
    assert text.strip()
    half = text[: len(text) // 2]
    s = asr.score(clip, [text, half, ""], lang)
    assert s[0] > s[1] and s[0] > s[2]  # the model's own transcript beats truncated/empty ones
    asr.close()
    fa = AlignerEngine()
    toks = tokenize(text)
    fa.align_window(clip, 30.0, [toks])
    times = [t.start for t in toks if t.start is not None]
    assert times and all(30.0 <= x <= 60.5 for x in times)
    assert times == sorted(times)
    fa.close()


def test_whisper_transcribes_real_clip():
    from lyrics_pipeline.audio import load_audio, segment
    from lyrics_pipeline.whisper import WhisperEngine

    song = sorted(TEST_DIR.glob("*.flac"))[0]
    clip = segment(load_audio(song), 30, 60)
    eng = WhisperEngine("whisper-large-v3-turbo", num_beams=1)
    out = eng.transcribe([clip], language="Japanese")
    eng.close()
    assert len(out) == 1 and out[0].text.strip()
