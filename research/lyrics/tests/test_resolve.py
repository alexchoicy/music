from lyrics_pipeline import resolve as rs
from lyrics_pipeline.text import Token, render, tokenize


def timed(text: str, t0: float = 0.0, step: float = 0.3) -> list[Token]:
    toks = tokenize(text)
    for i, t in enumerate(toks):
        t.start, t.end = t0 + i * step, t0 + (i + 1) * step
    return toks


def test_diff_finds_conflicts_and_keeps_hypotheses():
    a = timed("見知らぬ誰が嘘をしゃべる")
    b = timed("見知らぬ誰が主役しゃべる")
    d = rs.diff(a, b)
    assert len(d.conflicts) == 1
    c = d.conflicts[0]
    assert render(c.a) == "嘘を" and render(c.b) == "主役"
    rs.resolve_prefer(d, "a")
    out = rs.apply(d)
    assert render(out) == "見知らぬ誰が嘘をしゃべる"
    assert all("from:a" in t.flags for t in out if any(f.startswith("conflict:") for f in t.flags))
    assert c.to_dict()["a"] == "嘘を" and c.to_dict()["b"] == "主役"


def test_short_agreed_run_merges_conflicts():
    d = rs.diff(timed("abcdXeYghij"), timed("abcdQeZghij"), merge_gap=2)
    # single-unit Latin "words" here: whole strings are one unit each, so use CJK
    d = rs.diff(timed("一二三甲四乙五六七"), timed("一二三丙四丁五六七"), merge_gap=2)
    assert len(d.conflicts) == 1
    assert render(d.conflicts[0].a) == "甲四乙"


def test_insertion_conflict_with_empty_side():
    d = rs.diff(timed("一二三四"), timed("一二X三四"))
    assert len(d.conflicts) == 1
    c = d.conflicts[0]
    assert c.a == [] and render(c.b) == "X"
    rs.resolve_prefer(d, "a")
    assert render(rs.apply(d)) == "一二三四"


def test_repetition_prefers_text_seen_elsewhere():
    chorus = "君を愛してる"
    a = timed(f"{chorus}。今日は晴れ。{chorus}")
    b = timed(f"{chorus}。今日は晴れ。君を合して")
    d = rs.diff(a, b)
    rs.resolve_repetition(d, fallback="b")
    assert d.conflicts[0].choice == "a"
    assert not d.conflicts[0].uncertain


def test_acoustic_resolver_uses_scores_and_flags_disagreement():
    class FakeAsr:
        def __init__(self, prefer):
            self.prefer = prefer

        def score(self, wav, cands, language):
            return [0.0, -10.0] if self.prefer == "a" else [-10.0, 0.0]

    import numpy as np

    wav = np.zeros(16000 * 5, dtype=np.float32)
    a, b = timed("一二三甲四五六"), timed("一二三乙四五六")
    d = rs.diff(a, b)
    rs.resolve_acoustic(d, FakeAsr("a"), [("raw", wav), ("vox", wav)], "Chinese")
    assert d.conflicts[0].choice == "a" and not d.conflicts[0].uncertain

    class Split:
        def score(self, wav, cands, language):
            return [0.0, -1.0]  # A only slightly better

    d = rs.diff(a, b)
    rs.resolve_acoustic(d, Split(), [("vox", wav), ("raw", wav)], "Chinese", min_margin=2.0)
    c = d.conflicts[0]
    assert c.choice == "a" and c.uncertain and c.evidence["acoustic"]["decided_on"] == ["vox"]


def test_acoustic_llm_policy_never_trusts_llm_over_strong_acoustic():
    class Llm:
        def choose(self, d, language):
            return {c.id: {"choice": "b", "reason": "x"} for c in d.conflicts}

    class Asr:
        def score(self, wav, cands, language):
            return [0.0, -20.0]

    import numpy as np

    wav = np.zeros(16000 * 5, dtype=np.float32)
    d = rs.diff(timed("一二三甲四五六"), timed("一二三乙四五六"))
    rs.resolve_acoustic_llm(d, Asr(), [("raw", wav)], Llm(), "Chinese")
    c = d.conflicts[0]
    assert c.choice == "a" and c.uncertain and c.evidence["policy"] == "acoustic (llm disagrees)"


def test_llm_line_protocol_parsing():
    from lyrics_pipeline.llm import parse_decisions

    raw = "1: B - fits the chorus\n2: A — grammar\n3: unsure - unclear\n9: A - not requested\nnoise\n2: B - duplicate ignored"
    out = parse_decisions(raw, [1, 2, 3, 4])
    assert out == {
        1: {"choice": "b", "reason": "fits the chorus"},
        2: {"choice": "a", "reason": "grammar"},
        3: {"choice": "unsure", "reason": "unclear"},
    }


def test_conflict_oracle_and_accuracy():
    from lyrics_pipeline.evaluate import conflict_oracle, decision_accuracy

    d = rs.diff(timed("一二三甲四五六七乙八"), timed("一二三丙四五六七丁八"))
    assert len(d.conflicts) == 2
    rs.resolve_prefer(d, "a")
    oracle = conflict_oracle(d, "一二三甲四五六七丁八", "Chinese")
    assert oracle == {1: "a", 2: "b"}
    acc = decision_accuracy(d, oracle)
    assert acc["decisive"] == 2 and acc["accuracy"] == 0.5
