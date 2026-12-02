"""Line segmentation and .txt / .lrc / .json writers."""

from __future__ import annotations

import json
from pathlib import Path

from .text import Token, is_cjk_unit, render


def segment_lines(
    tokens: list[Token], min_units: int = 4, long_gap: float = 1.5, short_gap: float = 0.8, max_cjk: int = 22, max_latin: int = 12
) -> list[list[Token]]:
    """Split a token stream into display lines.

    Sung notes are often held, which the aligner reports as a pause between units, so pauses
    alone are weak evidence of a line break. A line ends at: a pause > `long_gap`; or an ASR
    sentence break / pause > `short_gap` once the line has `min_units` units. Over-long lines are
    split at their largest internal pause.
    """
    lines: list[list[Token]] = [[]]
    for t in tokens:
        cur = lines[-1]
        if cur:
            gap = (t.start - cur[-1].end) if (t.start is not None and cur[-1].end is not None) else 0.0
            if gap > long_gap or (len(cur) >= min_units and (t.break_before or gap > short_gap)):
                lines.append([])
        lines[-1].append(t)
    out: list[list[Token]] = []
    for line in lines:
        out += _split_long(line, max_cjk, max_latin)
    return [line for line in out if line]


def _split_long(line: list[Token], max_cjk: int, max_latin: int) -> list[list[Token]]:
    weight = sum(1 if is_cjk_unit(t.text) else max_cjk / max_latin for t in line)
    if weight <= max_cjk or len(line) < 4:
        return [line]
    # Split at the largest pause (or the space nearest the middle) in the central half.
    lo, hi = len(line) // 4, 3 * len(line) // 4

    def gap(i: int) -> float:
        a, b = line[i - 1].end, line[i].start
        g = (b - a) if (a is not None and b is not None) else 0.0
        return g + (0.05 if line[i].space_before else 0.0) - abs(i - len(line) / 2) * 1e-3

    cut = max(range(max(1, lo), max(lo + 1, hi)), key=gap)
    return _split_long(line[:cut], max_cjk, max_latin) + _split_long(line[cut:], max_cjk, max_latin)


def fmt_time(t: float) -> str:
    t = max(0.0, t)
    m = int(t // 60)
    s = t - m * 60
    return f"{m:02d}:{s:05.2f}"


def line_dict(line: list[Token]) -> dict:
    starts = [t.start for t in line if t.start is not None]
    ends = [t.end for t in line if t.end is not None]
    flags = sorted({f for t in line for f in t.flags if not f.startswith(("conflict:", "from:"))})
    return {
        "start": min(starts) if starts else None,
        "end": max(ends) if ends else None,
        "text": render(line),
        "flags": flags,
        "tokens": [t.to_dict() for t in line],
    }


def write_outputs(out_base: Path, lines: list[list[Token]], meta: dict, word_level: bool = True) -> dict:
    """Write <base>.txt, <base>.lrc (enhanced word timing when word_level), and <base>.json."""
    out_base.parent.mkdir(parents=True, exist_ok=True)

    def path(ext: str) -> Path:  # names like "hybrid-melband.acoustic" contain dots
        return out_base.parent / f"{out_base.name}{ext}"

    dl = [line_dict(line) for line in lines]
    path(".txt").write_text("\n".join(d["text"] for d in dl) + "\n", encoding="utf-8")

    lrc = []
    for key, tag in (("title", "ti"), ("artist", "ar"), ("album", "al")):
        if meta.get(key):
            lrc.append(f"[{tag}:{meta[key]}]")
    lrc.append("[by:lyrics-pipeline]")
    for line, d in zip(lines, dl):
        if d["start"] is None:
            continue
        if word_level:
            body = "".join(
                (" " if i and (t.space_before or not (is_cjk_unit(t.text) or is_cjk_unit(line[i - 1].text))) else "")
                + (f"<{fmt_time(t.start)}>" if t.start is not None else "")
                + t.text
                for i, t in enumerate(line)
            )
            if d["end"] is not None:
                body += f"<{fmt_time(d['end'])}>"
        else:
            body = d["text"]
        lrc.append(f"[{fmt_time(d['start'])}]{body}")
    path(".lrc").write_text("\n".join(lrc) + "\n", encoding="utf-8")

    doc = {**meta, "lines": dl}
    path(".json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc
