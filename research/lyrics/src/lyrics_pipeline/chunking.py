"""ASR chunking strategies and overlap stitching.

Strategies:
  full     one ASR pass over the whole song (Qwen3-ASR accepts up to 1200 s)
  fixed    non-overlapping ~chunk_sec pieces cut at the quietest point near each boundary
  overlap  chunk_sec windows with overlap_sec overlap, stitched with text+time anchors

Stitching overlapping chunks: both chunks transcribe the overlap region. Their tokens in
that region are sequence-aligned; the cut is made inside the matching block closest to the
overlap midpoint, so a word is neither dropped nor duplicated even if the aligner's times
disagree slightly. Without any matching block the cut falls back to the midpoint time and
tokens next to it are flagged `chunk_boundary_unverified`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from rapidfuzz.distance import Levenshtein

from .audio import ASR_SR
from .text import Token, match_key


@dataclass
class Chunk:
    start: float
    end: float


def plan_chunks(wav: np.ndarray, strategy: str, chunk_sec: float = 30.0, overlap_sec: float = 10.0, snap_sec: float = 3.0) -> list[Chunk]:
    dur = len(wav) / ASR_SR
    if strategy == "full" or dur <= chunk_sec:
        return [Chunk(0.0, dur)]
    if strategy == "fixed":
        from qwen_asr.inference.utils import split_audio_into_chunks

        out = []
        for piece, offset in split_audio_into_chunks(wav, ASR_SR, chunk_sec, search_expand_sec=min(5.0, chunk_sec / 6)):
            out.append(Chunk(offset, offset + len(piece) / ASR_SR))
        return out
    if strategy == "overlap":
        hop = chunk_sec - overlap_sec
        if hop <= 0:
            raise ValueError("overlap must be shorter than chunk length")
        energy = _energy(wav)
        out, s = [], 0.0
        while True:
            nominal_end = s + chunk_sec
            if nominal_end >= dur - 2:
                out.append(Chunk(round(s, 2), dur))
                break
            # Window edges go to the quietest point nearby so chunks rarely start/end mid-word.
            out.append(Chunk(round(s, 2), round(_quiet_point(energy, nominal_end, snap_sec), 2)))
            s = _quiet_point(energy, s + hop, snap_sec)
        # Avoid a tiny trailing chunk: extend the previous one instead.
        if len(out) > 1 and out[-1].end - out[-1].start < overlap_sec + 2:
            out.pop()
            out[-1].end = dur
        return out
    raise ValueError(f"unknown chunk strategy {strategy!r}")


_HOP = 0.1


def _energy(wav: np.ndarray) -> np.ndarray:
    """Mean absolute amplitude per 100 ms frame."""
    n = int(_HOP * ASR_SR)
    frames = len(wav) // n
    return np.abs(wav[: frames * n]).reshape(frames, n).mean(axis=1) if frames else np.zeros(1)


def _quiet_point(energy: np.ndarray, t: float, radius: float) -> float:
    a = max(0, int((t - radius) / _HOP))
    b = min(len(energy), int((t + radius) / _HOP) + 1)
    if b <= a:
        return t
    return (a + int(np.argmin(energy[a:b])) + 0.5) * _HOP


def _center(t: Token) -> float:
    return ((t.start or 0.0) + (t.end if t.end is not None else t.start or 0.0)) / 2


def stitch(chunks: list[Chunk], chunk_tokens: list[list[Token]], min_run: int = 2, max_skew: float = 2.0) -> tuple[list[Token], list[dict]]:
    """Merge per-chunk aligned tokens (absolute times) into one sequence. Returns tokens + boundary report."""
    if not chunk_tokens:
        return [], []
    merged = list(chunk_tokens[0])
    report = []
    for i in range(1, len(chunks)):
        prev_c, cur_c = chunks[i - 1], chunks[i]
        nxt = chunk_tokens[i]
        if cur_c.start >= prev_c.end:  # no overlap (fixed strategy)
            if nxt and merged:
                nxt[0].break_before = True
            merged += nxt
            continue
        ov_s, ov_e = cur_c.start, prev_c.end
        mid = (ov_s + ov_e) / 2
        a_idx = [k for k, t in enumerate(merged) if _center(t) >= ov_s]
        b_idx = [k for k, t in enumerate(nxt) if _center(t) <= ov_e]
        a_keys = [match_key(merged[k].text) for k in a_idx]
        b_keys = [match_key(nxt[k].text) for k in b_idx]
        best = None  # (score, cut index in merged, start index in nxt, run length)
        for blk in Levenshtein.opcodes(a_keys, b_keys).as_matching_blocks():
            if blk.size < min_run:
                continue
            for off in range(blk.size):
                ta, tb = merged[a_idx[blk.a + off]], nxt[b_idx[blk.b + off]]
                # Same text at clearly different times is a repeated phrase, not the same word.
                if abs(_center(ta) - _center(tb)) > max_skew:
                    continue
                score = abs(_center(ta) - mid) - 0.5 * min(blk.size, 4)
                if best is None or score < best[0]:
                    best = (score, a_idx[blk.a + off], b_idx[blk.b + off], blk.size)
        if best is not None:
            _, cut_a, start_b, size = best
            merged = merged[:cut_a] + nxt[start_b:]
            report.append(
                {"boundary": i, "overlap": [ov_s, ov_e], "method": "anchor", "anchor_text": nxt[start_b].text, "anchor_run": size}
            )
        else:
            keep_a = [t for t in merged if _center(t) < mid]
            keep_b = [t for t in nxt if _center(t) >= mid]
            for t in keep_a[-2:] + keep_b[:2]:
                t.flags = tuple(dict.fromkeys(t.flags + ("chunk_boundary_unverified",)))
            merged = keep_a + keep_b
            report.append(
                {"boundary": i, "overlap": [ov_s, ov_e], "method": "time_midpoint", "a_units": len(a_keys), "b_units": len(b_keys)}
            )
    return merged, report
