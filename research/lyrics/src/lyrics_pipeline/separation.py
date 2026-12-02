"""Vocal separation with RoFormer checkpoints via python-audio-separator.

Stems are cached by (content hash, model) so experiments never re-run separation.
"""

from __future__ import annotations

import hashlib
import logging
import shutil
import tempfile
from pathlib import Path

from .audio import to_wav
from .gpu import free_cuda

SEPARATORS = {
    # Kimberley Jensen MelBand-RoFormer vocals model (vocals SDR 12.6 on the audio-separator table).
    "melband": "vocals_mel_band_roformer.ckpt",
    # viperx BS-RoFormer ep317 (vocals SDR 12.97 on MUSDB18-HQ per its filename).
    "bsroformer": "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
}


def file_digest(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def separate_vocals(
    audio_path: str | Path,
    method: str,
    cache_dir: str | Path,
    model_dir: str | Path,
    segment_size: int = 256,
    overlap: int = 8,
    batch_size: int = 1,
    use_autocast: bool = True,
) -> Path:
    """Return the path of a cached 44.1 kHz vocals stem for `audio_path`."""
    audio_path = Path(audio_path)
    model_file = SEPARATORS.get(method, method)
    out = Path(cache_dir) / "stems" / file_digest(audio_path) / f"{Path(model_file).stem}.vocals.wav"
    if out.exists():
        return out

    from audio_separator.separator import Separator

    with tempfile.TemporaryDirectory(prefix="sep-") as tmp:
        src = to_wav(audio_path, Path(tmp) / "input.wav")
        sep = Separator(
            log_level=logging.WARNING,
            model_file_dir=str(model_dir),
            output_dir=tmp,
            output_single_stem="Vocals",
            use_autocast=use_autocast,
            mdxc_params={
                "segment_size": segment_size,
                "override_model_segment_size": False,
                "batch_size": batch_size,
                "overlap": overlap,
                "pitch_shift": 0,
            },
        )
        sep.load_model(model_filename=model_file)
        files = sep.separate(str(src), custom_output_names={"Vocals": "vocals"})
        produced = Path(tmp) / Path(files[0]).name
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(produced, out)
        del sep
    free_cuda()
    return out
