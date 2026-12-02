"""Energy-based vocal activity, used to place untimed lyrics before the first alignment pass.

On a separated vocal stem this is a usable singing detector; on a full mix it is close to
"always active", which is one reason lyrics-only alignment on the raw mix fails.
"""

from __future__ import annotations

import numpy as np

from .audio import ASR_SR

HOP = 0.01  # seconds per activity frame


def activity(wav: np.ndarray, rel_db: float = -35.0, win: float = 0.04) -> np.ndarray:
    """Boolean vocal-activity mask at 10 ms hops, relative to the loud (95th percentile) level."""
    hop = int(HOP * ASR_SR)
    n = int(win * ASR_SR)
    frames = max(1, (len(wav) - n) // hop + 1)
    idx = np.arange(frames)[:, None] * hop + np.arange(n)[None, :]
    idx = np.minimum(idx, len(wav) - 1)
    rms = np.sqrt(np.mean(wav[idx] ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    ref = np.percentile(db, 95)
    return db > ref + rel_db
