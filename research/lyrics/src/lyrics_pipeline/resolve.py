"""Combine two ASR hypotheses of the same song (e.g. raw mix vs separated vocals).

1. Diff: Levenshtein alignment over comparison units (case/width/kana-insensitive keys)
   splits the song into agreed passages and conflicts. Conflicts separated by fewer than
   `merge_gap` agreed units are merged so each conflict is a readable phrase.
2. Resolve each conflict with a policy:
     prefer-a / prefer-b   take one hypothesis wholesale (baselines)
     repetition            deterministic: the side whose text also occurs in agreed passages
                           elsewhere in the song (choruses repeat), else the fallback side
     acoustic              Qwen3-ASR teacher-forced log-likelihood of each candidate over the
                           local window of the separated vocals (other audio scored as evidence)
     llm                   ask an LLM to choose A/B/unsure using the whole draft as context
     acoustic+llm          accept when both agree; on disagreement keep the acoustic choice
                           and flag it; use the LLM only where acoustic evidence is weak
   Every decision keeps both original hypotheses, the evidence, and an `uncertain` flag
   when evidence is weak or contradictory. Nothing outside A or B is ever introduced.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rapidfuzz.distance import Levenshtein

from .text import Token, match_key, render


@dataclass
class Conflict:
    id: int
    a: list[Token]
    b: list[Token]
    a_pos: int  # index into hypothesis A where the conflict starts
    b_pos: int
    choice: str = ""  # "a" | "b"
    uncertain: bool = False
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "a": render(self.a),
            "b": render(self.b),
            "time": _span(self.a + self.b),
            "choice": self.choice,
            "chosen_text": render(self.a if self.choice == "a" else self.b),
            "uncertain": self.uncertain,
            "evidence": self.evidence,
        }


def _span(tokens: list[Token]) -> list[float] | None:
    ts = [t.start for t in tokens if t.start is not None] + [t.end for t in tokens if t.end is not None]
    return [min(ts), max(ts)] if ts else None


@dataclass
class Diff:
    """Interleaved agreed tokens (taken from A) and conflicts."""

    items: list[Token | Conflict]
    a: list[Token]
    b: list[Token]

    @property
    def conflicts(self) -> list[Conflict]:
        return [x for x in self.items if isinstance(x, Conflict)]

    def agreement(self) -> float:
        agreed = sum(1 for x in self.items if isinstance(x, Token))
        return agreed / max(1, max(len(self.a), len(self.b)))


def diff(a: list[Token], b: list[Token], merge_gap: int = 2) -> Diff:
    ka = [match_key(t.text) for t in a]
    kb = [match_key(t.text) for t in b]
    # Contiguous opcodes: [is_conflict, a0, a1, b0, b1]. Short agreed runs between two
    # conflicts are absorbed so the conflict reads as one phrase.
    merged: list[list] = []
    for op in Levenshtein.opcodes(ka, kb):
        conf = op.tag != "equal"
        if merged and conf and merged[-1][0]:
            merged[-1][2], merged[-1][4] = op.src_end, op.dest_end
        elif conf and len(merged) >= 2 and not merged[-1][0] and merged[-1][2] - merged[-1][1] < merge_gap and merged[-2][0]:
            merged.pop()
            merged[-1][2], merged[-1][4] = op.src_end, op.dest_end
        else:
            merged.append([conf, op.src_start, op.src_end, op.dest_start, op.dest_end])
    items: list[Token | Conflict] = []
    cid = 0
    for conf, a0, a1, b0, b1 in merged:
        if not conf:
            for k in range(a1 - a0):
                ta, tb = a[a0 + k], b[b0 + k]
                items.append(Token(ta.text, ta.start, ta.end, ta.space_before, ta.break_before or tb.break_before, ta.flags))
        else:
            cid += 1
            items.append(Conflict(cid, a[a0:a1], b[b0:b1], a0, b0))
    return Diff(items, a, b)


def apply(d: Diff, fallback: str = "b") -> list[Token]:
    """Materialize the resolved transcript. Uncertain conflicts take their chosen side and are flagged."""
    out: list[Token] = []
    for x in d.items:
        if isinstance(x, Token):
            out.append(x)
            continue
        choice = x.choice or fallback
        src = x.a if choice == "a" else x.b
        tag = f"conflict:{x.id}"
        for k, t in enumerate(src):
            flags = t.flags + (tag, f"from:{choice}") + (("uncertain",) if x.uncertain else ())
            out.append(Token(t.text, t.start, t.end, t.space_before, t.break_before or (k == 0 and _first_break(x)), flags))
    return out


def _first_break(c: Conflict) -> bool:
    return any(t.break_before for t in c.a[:1] + c.b[:1])


# ---------------------------------------------------------------- deterministic policies


def resolve_prefer(d: Diff, side: str) -> None:
    for c in d.conflicts:
        c.choice = side
        c.evidence["policy"] = f"prefer-{side}"


def resolve_repetition(d: Diff, fallback: str = "b", ngram: int = 3, context: int = 2) -> None:
    """Prefer the candidate that, with its neighbouring agreed units, recurs in agreed text elsewhere.

    Choruses repeat, so a phrase that both recognizers agreed on at another point of the song is
    strong evidence for the candidate that reproduces it here.
    """
    agreed = [match_key(x.text) for x in d.items if isinstance(x, Token)]
    grams: dict[tuple, int] = {}
    for i in range(len(agreed) - ngram + 1):
        g = tuple(agreed[i : i + ngram])
        grams[g] = grams.get(g, 0) + 1

    def support(keys: list[str], own: set[tuple]) -> float:
        cand = [tuple(keys[i : i + ngram]) for i in range(len(keys) - ngram + 1)]
        # Only n-grams touching the candidate count; n-grams made purely of local context are
        # shared by both sides. `own` removes the local context's own occurrence.
        cand = [g for g in cand if g not in own]
        if not cand:
            return 0.0
        return sum(1 for g in cand if grams.get(g, 0) > 0) / len(cand)

    for c in d.conflicts:
        win = conflict_window(d, c, context=context, pad=0.0, require_times=False)
        before, after = win[2], win[3]
        ctx_b = [match_key(t.text) for t in before]
        ctx_a = [match_key(t.text) for t in after]
        own = {tuple(ctx_b[i : i + ngram]) for i in range(len(ctx_b) - ngram + 1)}
        own |= {tuple(ctx_a[i : i + ngram]) for i in range(len(ctx_a) - ngram + 1)}
        ka = ctx_b + [match_key(t.text) for t in c.a] + ctx_a
        kb = ctx_b + [match_key(t.text) for t in c.b] + ctx_a
        sa, sb = support(ka, own), support(kb, own)
        c.evidence["repetition"] = {"a": round(sa, 3), "b": round(sb, 3)}
        if abs(sa - sb) >= 0.34:
            c.choice = "a" if sa > sb else "b"
        else:
            c.choice = fallback
            c.uncertain = True


def conflict_window(
    d: Diff, c: Conflict, context: int = 4, pad: float = 0.6, require_times: bool = True
) -> tuple[float, float, list, list] | None:
    """Audio window and surrounding agreed tokens for a conflict."""
    idx = next(i for i, x in enumerate(d.items) if x is c)
    before: list[Token] = []
    for x in reversed(d.items[:idx]):
        if not isinstance(x, Token) or len(before) >= context:
            break
        before.insert(0, x)
    after: list[Token] = []
    for x in d.items[idx + 1 :]:
        if not isinstance(x, Token) or len(after) >= context:
            break
        after.append(x)
    span = _span(before + c.a + c.b + after)
    if span is None:
        return None if require_times else (0.0, 0.0, before, after)
    return max(0.0, span[0] - pad), span[1] + pad, before, after


def resolve_acoustic(
    d: Diff, asr, audios: list, language: str, min_margin: float = 2.0, fallback: str = "b", decide_on: list[str] | None = None
) -> None:
    """Teacher-forced rescoring of both candidates over the conflict's local audio window.

    `audios` is a list of (name, 16 kHz mono wav). The decision uses the summed margin over the
    audios named in `decide_on` (default: the first; the pipelines pass separated vocal stems).
    Other audios are scored as recorded evidence only: measured against references, rescoring on
    the full mix picked the right side less often than simply preferring the vocals hypothesis.
    """
    from .audio import segment

    decide_on = decide_on or [audios[0][0]]
    for c in d.conflicts:
        win = conflict_window(d, c)
        if win is None:
            c.choice, c.uncertain = fallback, True
            c.evidence["acoustic"] = {"error": "no timing"}
            continue
        s, e, before, after = win
        cand_a = render(before + c.a + after)
        cand_b = render(before + c.b + after)
        per_audio = {}
        for name, wav in audios:
            la, lb = asr.score(segment(wav, s, e), [cand_a, cand_b], language)
            per_audio[name] = {"a": round(la, 2), "b": round(lb, 2)}
        margin = sum(per_audio[n]["a"] - per_audio[n]["b"] for n in decide_on)
        c.evidence["acoustic"] = {
            "window": [round(s, 2), round(e, 2)],
            "scores": per_audio,
            "decided_on": decide_on,
            "margin_a_minus_b": round(margin, 2),
        }
        c.choice = "a" if margin > 0 else "b"
        c.uncertain = abs(margin) < min_margin


def resolve_llm(d: Diff, llm, language: str | None, fallback: str = "b") -> None:
    decisions = llm.choose(d, language)
    for c in d.conflicts:
        dec = decisions.get(c.id, {"choice": "unsure", "reason": "missing from LLM response"})
        c.evidence["llm"] = dec
        if dec["choice"] in ("a", "b"):
            c.choice = dec["choice"]
        else:
            c.choice, c.uncertain = fallback, True


def resolve_acoustic_llm(
    d: Diff, asr, audios, llm, language: str, min_margin: float = 2.0, fallback: str = "b", decide_on: list[str] | None = None
) -> None:
    resolve_acoustic(d, asr, audios, language, min_margin, fallback, decide_on)
    acoustic = {c.id: (c.choice, c.uncertain) for c in d.conflicts}
    decisions = llm.choose(d, language)
    for c in d.conflicts:
        a_choice, a_unc = acoustic[c.id]
        dec = decisions.get(c.id, {"choice": "unsure", "reason": "missing from LLM response"})
        c.evidence["llm"] = dec
        l_choice = dec["choice"]
        if l_choice == a_choice:
            c.choice, c.uncertain = a_choice, False
            c.evidence["policy"] = "agree"
        elif l_choice not in ("a", "b"):
            c.choice, c.uncertain = a_choice, a_unc
            c.evidence["policy"] = "acoustic (llm unsure)"
        elif a_unc:
            c.choice, c.uncertain = l_choice, True
            c.evidence["policy"] = "llm (weak acoustic evidence)"
        else:
            c.choice, c.uncertain = a_choice, True
            c.evidence["policy"] = "acoustic (llm disagrees)"
