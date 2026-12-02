"""Qwen3-ForcedAligner wrapper: script-aware tokenization and overlapping-window alignment.

The aligner model itself is language-agnostic; the `language` argument of the upstream API
only selects the word tokenizer. Choosing the tokenizer per line (by script) lets one song
mix Japanese, Korean, Chinese and English lines.

Measured on sung audio (see REPORT.md): the aligner is accurate in the middle of short windows
but unreliable at window edges (a phrase after silence or after a cut is pulled to the edge)
and degrades sharply on long windows (median line error ~1 s at 60 s, >20 s at 120 s). Lines
are therefore aligned in overlapping ~30 s windows and each token keeps the estimate from the
window where it lies most centrally.
"""

from __future__ import annotations

import copy

import numpy as np
import torch
from rapidfuzz.distance import Levenshtein

from .asr import torch_dtype
from .audio import ASR_SR, segment
from .gpu import free_cuda
from .text import Token, detect_script, nfkc, render

ALIGNER_MODEL = "Qwen/Qwen3-ForcedAligner-0.6B"
_SCRIPT_LANG = {"ja": "Japanese", "ko": "Korean", "zh": "Chinese", "latin": "English"}


class AlignerEngine:
    def __init__(self, model: str = ALIGNER_MODEL, dtype: str = "fp16"):
        from qwen_asr import Qwen3ForcedAligner

        self.fa = Qwen3ForcedAligner.from_pretrained(
            model, dtype=torch_dtype(dtype), device_map="cuda:0" if torch.cuda.is_available() else "cpu"
        )

    def close(self) -> None:
        del self.fa
        free_cuda()

    def _words(self, line: list[Token]) -> list[str]:
        text = render(line)
        lang = _SCRIPT_LANG[detect_script(text)]
        words, _ = self.fa.aligner_processor.encode_timestamp(text, lang)
        return words

    @torch.no_grad()
    def _align_words(self, wav: np.ndarray, words: list[str]) -> list[tuple[float, float]]:
        fa = self.fa
        input_text = "<|audio_start|><|audio_pad|><|audio_end|>" + "<timestamp><timestamp>".join(words) + "<timestamp><timestamp>"
        inputs = fa.processor(text=[input_text], audio=[wav], return_tensors="pt", padding=True)
        inputs = inputs.to(fa.model.device).to(fa.model.dtype)
        logits = fa.model.thinker(**inputs).logits
        ids = inputs["input_ids"][0]
        out_ids = logits.argmax(dim=-1)[0][ids == fa.timestamp_token_id]
        ms = (out_ids * fa.timestamp_segment_time).cpu().numpy()
        parsed = fa.aligner_processor.parse_timestamp(words, ms)
        return [(p["start_time"] / 1000.0, p["end_time"] / 1000.0) for p in parsed]

    def align_window(self, wav: np.ndarray, offset: float, lines: list[list[Token]]) -> None:
        """Align `lines` against `wav` (which starts at `offset` s) and set token times in place."""
        words: list[str] = []
        owners: list[int] = []
        for li, line in enumerate(lines):
            w = self._words(line)
            words += w
            owners += [li] * len(w)
        if not words:
            return
        times = self._align_words(wav, words)
        for li, line in enumerate(lines):
            idx = [i for i, o in enumerate(owners) if o == li]
            _assign_times(line, [words[i] for i in idx], [times[i] for i in idx], offset)


def _assign_times(line: list[Token], words: list[str], times: list[tuple[float, float]], offset: float) -> None:
    """Map aligner word times onto comparison tokens through a character-level alignment."""
    tok_chars: list[int] = []  # token index per character
    tok_str = []
    for ti, t in enumerate(line):
        s = nfkc(t.text).lower()
        tok_str.append(s)
        tok_chars += [ti] * len(s)
    word_chars: list[tuple[int, int]] = []  # (word index, position in word)
    for wi, w in enumerate(words):
        word_chars += [(wi, k) for k in range(len(w))]
    a = "".join(tok_str)
    b = "".join(nfkc(w).lower() for w in words)
    char_time: dict[int, tuple[float, float]] = {}
    for op in Levenshtein.opcodes(a, b):
        if op.tag not in ("equal", "replace"):
            continue
        for k in range(min(op.src_end - op.src_start, op.dest_end - op.dest_start)):
            wi, pos = word_chars[op.dest_start + k]
            s, e = times[wi]
            n = len(words[wi])
            char_time[op.src_start + k] = (s + (e - s) * pos / n, s + (e - s) * (pos + 1) / n)
    for ti, tok in enumerate(line):
        ts = [char_time[c] for c, owner in enumerate(tok_chars) if owner == ti and c in char_time]
        if ts:
            tok.start = round(offset + min(t[0] for t in ts), 3)
            tok.end = round(offset + max(t[1] for t in ts), 3)
            flags = tuple(f for f in tok.flags if f != "unaligned")
            tok.flags = flags + (("align_zero_length",) if tok.end - tok.start < 1e-3 else ())
        else:
            tok.flags = tuple(dict.fromkeys(tok.flags + ("unaligned",)))
    _fill_unaligned(line)


def _fill_unaligned(line: list[Token]) -> None:
    for i, t in enumerate(line):
        if t.start is not None:
            continue
        prev = next((line[j].end for j in range(i - 1, -1, -1) if line[j].end is not None), None)
        nxt = next((line[j].start for j in range(i + 1, len(line)) if line[j].start is not None), None)
        if prev is not None or nxt is not None:
            t.start = t.end = prev if prev is not None else nxt


def approx_line_span(line: list[Token]) -> tuple[float, float] | None:
    ts = [t.start for t in line if t.start is not None] + [t.end for t in line if t.end is not None]
    return (min(ts), max(ts)) if ts else None


def estimate_spans(lines: list[list[Token]], dur: float) -> list[tuple[float, float]]:
    """Approximate (start, end) per line; untimed lines are interpolated by index between timed ones."""
    spans = [approx_line_span(line) for line in lines]
    known = [i for i, s in enumerate(spans) if s]
    if not known:
        raise ValueError("no line has an approximate time")
    est: list[tuple[float, float]] = []
    for i, s in enumerate(spans):
        if s:
            est.append(s)
            continue
        lo = max((k for k in known if k < i), default=None)
        hi = min((k for k in known if k > i), default=None)
        a = spans[lo][1] if lo is not None else 0.0
        b = spans[hi][0] if hi is not None else dur
        n_lo = lo if lo is not None else -1
        n_hi = hi if hi is not None else len(lines)
        # Untimed lines share the gap between timed neighbours equally.
        k, m = i - n_lo - 1, n_hi - n_lo - 1
        t0 = a + (b - a) * k / m
        t1 = a + (b - a) * (k + 1) / m
        est.append((t0, t1))
    return est


def estimate_from_activity(lines: list[list[Token]], active: np.ndarray) -> list[tuple[float, float]]:
    """Prior times for untimed lyrics: spread lines over vocal-active time in proportion to length."""
    from .vad import HOP

    cum = np.cumsum(active.astype(np.float64)) * HOP  # active seconds up to each frame
    total = cum[-1] if len(cum) else 0.0
    weights = np.array([max(1, len(line)) for line in lines], dtype=np.float64)
    edges = np.concatenate([[0.0], np.cumsum(weights)]) / weights.sum() * total
    frames = np.searchsorted(cum, edges, side="right")
    return [(frames[i] * HOP, frames[i + 1] * HOP) for i in range(len(lines))]


def align_overlapping(
    engine: AlignerEngine,
    wav: np.ndarray,
    lines: list[list[Token]],
    win: float = 30.0,
    hop: float = 15.0,
    slack: float = 1.0,
    prior: list[tuple[float, float]] | None = None,
) -> int:
    """Align lines that have approximate times using overlapping windows; keep central estimates.

    Every window aligns the lines whose approximate span lies inside it (with `slack`). A token
    can be aligned by several windows; the estimate kept is the one farthest from its window's
    edges, because the aligner is least reliable at window boundaries. Lines without approximate
    times are interpolated between timed neighbours (or taken from `prior`). Returns how many
    tokens received no estimate (they keep their approximate times and are flagged `unaligned`).
    """
    dur = len(wav) / ASR_SR
    spans = prior or estimate_spans(lines, dur)
    best: dict[tuple[int, int], tuple[float, float, float]] = {}  # (line, tok) -> (centrality, start, end)
    windows: list[tuple[float, list[int]]] = []
    s = 0.0
    while True:
        e = min(dur, s + win)
        windows.append((s, [i for i, sp in enumerate(spans) if sp[0] >= s - slack and sp[1] <= e + slack]))
        if e >= dur:
            break
        s += hop
    covered = {i for _, ids in windows for i in ids}
    for i, sp in enumerate(spans):  # lines too long for any window get one centred on them
        if i not in covered:
            windows.append((max(0.0, min(dur - win, (sp[0] + sp[1] - win) / 2)), [i]))
    for s, ids in windows:
        if not ids:
            continue
        e = min(dur, s + win)
        group = [copy.deepcopy(lines[i]) for i in ids]
        for line in group:
            for t in line:
                t.start = t.end = None
        engine.align_window(segment(wav, s, e), s, group)
        for i, line in zip(ids, group):
            for k, t in enumerate(line):
                if t.start is None or "unaligned" in t.flags:
                    continue
                c = (t.start + (t.end or t.start)) / 2
                centrality = min(c - s if s > 0 else win, e - c if e < dur else win)
                if (i, k) not in best or centrality > best[(i, k)][0]:
                    best[(i, k)] = (centrality, t.start, t.end)
    missing = 0
    for i, line in enumerate(lines):
        for k, t in enumerate(line):
            if (i, k) in best:
                _, t.start, t.end = best[(i, k)]
                t.flags = tuple(f for f in t.flags if f != "unaligned")
            else:
                missing += 1
                t.flags = tuple(dict.fromkeys(t.flags + ("unaligned",)))
    _make_monotonic([t for line in lines for t in line])
    return missing


def _make_monotonic(tokens: list[Token]) -> None:
    """Make start times non-decreasing without letting one outlier drag its neighbours.

    Estimates chosen from different windows can disagree. The longest non-decreasing subsequence
    of start times is kept as anchors; every other token is re-placed by linear interpolation
    between the surrounding anchors and flagged `time_interpolated`.
    """
    idx = [i for i, t in enumerate(tokens) if t.start is not None]
    if len(idx) < 2:
        return
    starts = [tokens[i].start for i in idx]
    # Longest non-decreasing subsequence (patience sorting with predecessor links).
    tails: list[int] = []
    prev = [-1] * len(starts)
    for k, v in enumerate(starts):
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if starts[tails[mid]] <= v:
                lo = mid + 1
            else:
                hi = mid
        prev[k] = tails[lo - 1] if lo else -1
        if lo == len(tails):
            tails.append(k)
        else:
            tails[lo] = k
    keep = set()
    k = tails[-1]
    while k != -1:
        keep.add(k)
        k = prev[k]
    anchors = sorted(keep)
    for k in range(len(starts)):
        if k in keep:
            continue
        lo = max((a for a in anchors if a < k), default=None)
        hi = min((a for a in anchors if a > k), default=None)
        t = tokens[idx[k]]
        if lo is None:
            new = tokens[idx[hi]].start
        elif hi is None:
            new = tokens[idx[lo]].end if tokens[idx[lo]].end is not None else tokens[idx[lo]].start
        else:
            a_t, b_t = tokens[idx[lo]].start, tokens[idx[hi]].start
            new = a_t + (b_t - a_t) * (k - lo) / (hi - lo)
        dur = (t.end - t.start) if t.end is not None else 0.0
        t.start = round(new, 3)
        t.end = round(new + max(0.0, dur), 3)
        t.flags = tuple(dict.fromkeys(t.flags + ("time_interpolated",)))


def align_iterative(
    engine: AlignerEngine,
    wav: np.ndarray,
    lines: list[list[Token]],
    prior: list[tuple[float, float]] | None,
    passes: int = 3,
    win: float = 30.0,
    hop: float = 15.0,
) -> int:
    """Repeat overlapping alignment, each pass using the previous pass's times as the prior."""
    missing = 0
    for k in range(passes):
        missing = align_overlapping(engine, wav, lines, win, hop, prior=prior if k == 0 else None)
    return missing


def flag_order(lines: list[list[Token]]) -> int:
    """Flag lines that start before the previous line (alignment went backwards)."""
    bad = 0
    prev = None
    for line in lines:
        span = approx_line_span(line)
        if span is None:
            continue
        if prev is not None and span[0] < prev - 0.05:
            bad += 1
            line[0].flags = tuple(dict.fromkeys(line[0].flags + ("order_violation",)))
        prev = max(prev or 0.0, span[0])
    return bad
