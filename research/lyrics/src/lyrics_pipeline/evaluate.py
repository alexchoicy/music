"""Accuracy metrics against reference lyrics.

Text:   MER (mixed error rate) over comparison units: one unit per CJK/kana/Hangul character,
        one per Latin word. Chinese is folded to Simplified on both sides (opencc t2s) so
        script choice is not counted as an error. For Japanese we also report a reading-level
        CER (both sides converted to hiragana with pykakasi), which separates "misheard" from
        "heard correctly but written with different kanji/kana".
Timing: each reference line's start time is compared with the hypothesis time of the token
        that the reference line's first unit is aligned to (only when that unit matches).
"""

from __future__ import annotations

from functools import lru_cache

from rapidfuzz.distance import Levenshtein

from .lyrics import TimedLine
from .text import Token, match_key, tokenize, units


@lru_cache(maxsize=1)
def _t2s():
    import opencc

    return opencc.OpenCC("t2s.json")


@lru_cache(maxsize=1)
def _kakasi():
    import pykakasi

    return pykakasi.kakasi()


def fold(text: str, language: str | None) -> str:
    if language in ("Chinese", "Cantonese"):
        return _t2s().convert(text)
    return text


def reading(text: str) -> str:
    return "".join(x["hira"] for x in _kakasi().convert(text))


def error_rate(ref: list[str], hyp: list[str]) -> dict:
    ops = Levenshtein.editops(ref, hyp)
    s = sum(1 for o in ops if o.tag == "replace")
    d = sum(1 for o in ops if o.tag == "delete")
    i = sum(1 for o in ops if o.tag == "insert")
    n = max(1, len(ref))
    return {"rate": round((s + d + i) / n, 4), "sub": s, "del": d, "ins": i, "ref_units": len(ref), "hyp_units": len(hyp)}


def text_metrics(ref_text: str, hyp_text: str, language: str | None) -> dict:
    ref = [match_key(u) for u in units(fold(ref_text, language))]
    hyp = [match_key(u) for u in units(fold(hyp_text, language))]
    out = {"mer": error_rate(ref, hyp)}
    if language == "Japanese":
        out["reading_cer"] = error_rate(list(reading("".join(ref))), list(reading("".join(hyp))))
    return out


def timing_metrics(ref_lines: list[TimedLine], hyp_tokens: list[Token], language: str | None) -> dict | None:
    timed = [ln for ln in ref_lines if ln.time is not None]
    if not timed:
        return None
    ref_keys: list[str] = []
    line_first: list[tuple[int, float]] = []  # (index of first unit, ref time)
    for ln in timed:
        u = [match_key(x.text) for x in tokenize(fold(ln.text, language))]
        if u:
            line_first.append((len(ref_keys), ln.time))
            ref_keys += u
    hyp = [t for t in hyp_tokens if t.start is not None]
    hyp_keys = [match_key(fold(t.text, language)) for t in hyp]
    mapping: dict[int, int] = {}
    for op in Levenshtein.opcodes(ref_keys, hyp_keys):
        if op.tag == "equal":
            for k in range(op.src_end - op.src_start):
                mapping[op.src_start + k] = op.dest_start + k
    errs = [hyp[mapping[i]].start - t for i, t in line_first if i in mapping]
    if not errs:
        return {"lines": len(line_first), "evaluated": 0}
    ab = sorted(abs(e) for e in errs)
    return {
        "lines": len(line_first),
        "evaluated": len(errs),
        "coverage": round(len(errs) / len(line_first), 3),
        "median_abs": round(ab[len(ab) // 2], 3),
        "mean_abs": round(sum(ab) / len(ab), 3),
        "mean_signed": round(sum(errs) / len(errs), 3),
        "within_0.3s": round(sum(e <= 0.3 for e in ab) / len(ab), 3),
        "within_0.5s": round(sum(e <= 0.5 for e in ab) / len(ab), 3),
        "within_1.0s": round(sum(e <= 1.0 for e in ab) / len(ab), 3),
    }


def conflict_oracle(d, ref_text: str, language: str | None) -> dict[int, str]:
    """For each conflict, the side ('a'/'b') that lowers the error against the reference, or 'tie'.

    Every other conflict is held at its resolved choice, so this measures each decision in context.
    """
    from .resolve import Conflict

    ref = [match_key(u) for u in units(fold(ref_text, language))]

    def keys(override: tuple[int, str] | None) -> list[str]:
        out: list[str] = []
        for x in d.items:
            if isinstance(x, Conflict):
                side = override[1] if override and override[0] == x.id else (x.choice or "b")
                out += [match_key(fold(t.text, language)) for t in (x.a if side == "a" else x.b)]
            else:
                out.append(match_key(fold(x.text, language)))
        return out

    result = {}
    for c in d.conflicts:
        ea = Levenshtein.distance(ref, keys((c.id, "a")))
        eb = Levenshtein.distance(ref, keys((c.id, "b")))
        result[c.id] = "a" if ea < eb else "b" if eb < ea else "tie"
    return result


def decision_accuracy(d, oracle: dict[int, str]) -> dict:
    """How often a resolver picked the better side, overall and for its confident decisions."""
    decisive = [c for c in d.conflicts if oracle.get(c.id) in ("a", "b")]
    conf = [c for c in decisive if not c.uncertain]
    unc = [c for c in decisive if c.uncertain]

    def acc(cs):
        return round(sum(c.choice == oracle[c.id] for c in cs) / len(cs), 3) if cs else None

    return {
        "conflicts": len(d.conflicts),
        "decisive": len(decisive),
        "oracle_prefers_a": sum(oracle[c.id] == "a" for c in decisive),
        "accuracy": acc(decisive),
        "confident": len(conf),
        "confident_accuracy": acc(conf),
        "uncertain": len(unc),
        "uncertain_accuracy": acc(unc),
    }
