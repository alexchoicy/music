"""Existing lyrics: parsing, anchoring to an ASR hypothesis, and optional repeat filling.

Published lyrics are the authority for wording/orthography, but often differ from what is
sung (omitted repeats such as "chorus x2", ad-libs, alternate versions). ASR supplies:
  - approximate times for lyric lines (to place <=170 s aligner windows),
  - evidence of sung passages the lyric sheet omits.
In `fill` mode an unmatched ASR passage is replaced by the best-matching lyric line when the
match is strong (flag `inserted_repeat`); otherwise it is reported, never silently inserted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from .text import Token, match_key, tokenize

_LRC_TIME = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
_LRC_TAG = re.compile(r"^\[[a-zA-Z]+:.*\]$")
_SECTION = re.compile(r"^[\[(（【].{0,30}[\])）】]$")
_WORD_TIME = re.compile(r"<\d+:\d+(?:\.\d+)?>")


@dataclass
class TimedLine:
    time: float | None
    text: str


def parse_lyrics(path: str | Path) -> list[TimedLine]:
    """Read .lrc (keeps line times) or plain text. Drops metadata tags, section labels, and blank lines."""
    out: list[TimedLine] = []
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or _LRC_TAG.match(line):
            continue
        times = [int(m) * 60 + float(s) for m, s in _LRC_TIME.findall(line)]
        text = _WORD_TIME.sub("", _LRC_TIME.sub("", line)).strip()
        if not text or _SECTION.match(text):
            continue
        for t in times or [None]:
            out.append(TimedLine(t, text))
    if any(t.time is not None for t in out):
        out.sort(key=lambda t: (t.time is None, t.time or 0.0))
    return out


def lines_to_tokens(lines: list[TimedLine]) -> list[list[Token]]:
    result = []
    for ln in lines:
        toks = tokenize(ln.text)
        if toks:
            toks[0].break_before = True
            result.append(toks)
    return result


def anchor(lyric_lines: list[list[Token]], asr: list[Token]) -> dict:
    """Copy approximate times from matching ASR tokens onto lyric tokens. Returns match stats."""
    flat = [t for line in lyric_lines for t in line]
    ka = [match_key(t.text) for t in flat]
    kb = [match_key(t.text) for t in asr]
    matched = 0
    unmatched_asr: list[tuple[int, int]] = []
    for op in Levenshtein.opcodes(ka, kb):
        if op.tag == "equal":
            for k in range(op.src_end - op.src_start):
                src, ref = flat[op.src_start + k], asr[op.dest_start + k]
                src.start, src.end = ref.start, ref.end
            matched += op.src_end - op.src_start
        elif op.tag in ("insert", "replace") and op.dest_end - op.dest_start > op.src_end - op.src_start:
            unmatched_asr.append((op.dest_start, op.dest_end))
    return {
        "lyric_units": len(flat),
        "asr_units": len(asr),
        "matched_units": matched,
        "lyric_coverage": round(matched / max(1, len(flat)), 3),
        "asr_coverage": round(matched / max(1, len(asr)), 3),
        "unmatched_asr_spans": unmatched_asr,
    }


def fill_repeats(
    lyric_lines: list[list[Token]], asr: list[Token], spans: list[tuple[int, int]], min_units: int = 6, min_score: float = 75.0
) -> tuple[list[list[Token]], list[dict]]:
    """Insert copies of lyric lines for long sung passages that the lyric sheet omits."""
    texts = ["".join(match_key(t.text) for t in line) for line in lyric_lines]
    report: list[dict] = []
    inserts: list[tuple[float, list[Token]]] = []
    for s, e in spans:
        if e - s < min_units:
            continue
        # Split the unmatched ASR passage at its own sentence breaks.
        pieces: list[list[Token]] = [[]]
        for t in asr[s:e]:
            if t.break_before and pieces[-1]:
                pieces.append([])
            pieces[-1].append(t)
        for piece in pieces:
            if len(piece) < 3 or piece[0].start is None:
                continue
            key = "".join(match_key(t.text) for t in piece)
            best = max(range(len(texts)), key=lambda i: fuzz.ratio(key, texts[i]), default=None)
            score = fuzz.ratio(key, texts[best]) if best is not None else 0.0
            entry = {"time": piece[0].start, "asr_text": "".join(t.text for t in piece), "best_line": best, "score": round(score, 1)}
            if best is not None and score >= min_score:
                copy = [Token(t.text, None, None, t.space_before, t.break_before, ("inserted_repeat",)) for t in lyric_lines[best]]
                copy[0].start = piece[0].start
                copy[-1].end = piece[-1].end
                inserts.append((piece[0].start, copy))
                entry["action"] = "inserted"
            else:
                entry["action"] = "reported"
            report.append(entry)
    if not inserts:
        return lyric_lines, report
    out = list(lyric_lines)
    for t0, copy in sorted(inserts, key=lambda x: x[0]):
        pos = next((i for i, line in enumerate(out) if (line[0].start is not None and line[0].start > t0)), len(out))
        out.insert(pos, copy)
    return out, report
