import numpy as np

from lyrics_pipeline.aligner import (
    _assign_times,
    align_overlapping,
    estimate_from_activity,
    estimate_spans,
    flag_order,
)
from lyrics_pipeline.chunking import Chunk, plan_chunks, stitch
from lyrics_pipeline.text import Token, render, tokenize


def timed(text, t0, step=0.5):
    toks = tokenize(text)
    for i, t in enumerate(toks):
        t.start, t.end = t0 + i * step, t0 + i * step + step * 0.9
    return toks


def test_plan_overlap_chunks_cover_song():
    wav = np.zeros(16000 * 95, dtype=np.float32)
    chunks = plan_chunks(wav, "overlap", 30, 10)
    assert chunks[0].start == 0 and chunks[-1].end == 95
    for a, b in zip(chunks, chunks[1:]):
        assert b.start < a.end  # overlapping


def test_plan_fixed_chunks_are_contiguous():
    rng = np.random.default_rng(0)
    wav = rng.standard_normal(16000 * 100).astype(np.float32) * 0.1
    chunks = plan_chunks(wav, "fixed", 30)
    assert abs(chunks[-1].end - 100) < 1e-6
    for a, b in zip(chunks, chunks[1:]):
        assert abs(a.end - b.start) < 1e-6


def test_stitch_no_duplicates_or_gaps_with_anchor():
    # Song text 0..39 (one CJK unit per 0.5 s). Chunk 1 covers 0-12 s, chunk 2 covers 8-20 s.
    full = "一二三四五六七八九十甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥天地玄黃宇宙洪荒"
    toks = timed(full, 0.0)
    c1 = [Token(t.text, t.start, t.end) for t in toks if t.start < 12]
    # Second chunk sees the same overlap words, slightly shifted times (aligner disagreement).
    c2 = [Token(t.text, t.start + 0.15, t.end + 0.15) for t in toks if t.start >= 8 and t.start < 20]
    merged, report = stitch([Chunk(0, 12), Chunk(8, 20)], [c1, c2])
    assert render(merged) == full[:40]
    assert report[0]["method"] == "anchor"


def test_stitch_falls_back_to_time_cut_when_texts_disagree():
    c1 = timed("一二三四五六七八", 0.0)
    c2 = timed("甲乙丙丁戊己庚辛", 2.0)
    merged, report = stitch([Chunk(0, 4), Chunk(2, 6)], [c1, c2])
    assert report[0]["method"] == "time_midpoint"
    assert any("chunk_boundary_unverified" in t.flags for t in merged)


class EdgeBiasedAligner:
    """Fake aligner: exact in the window middle, snaps tokens within 3 s of an edge to that edge."""

    def __init__(self, truth):
        self.truth = truth  # text -> true start
        self.calls = []

    def align_window(self, wav, offset, lines):
        end = offset + len(wav) / 16000
        self.calls.append((offset, end))
        for line in lines:
            for t in line:
                true = self.truth[t.text]
                s = offset if true - offset < 3 and offset > 0 else end if end - true < 3 else true
                t.start, t.end = s, s + 0.2


def test_align_overlapping_prefers_central_estimates():
    text = "一二三四五六七八九十甲乙丙丁戊己庚辛壬癸"
    truth = {ch: 2.0 + i * 4.0 for i, ch in enumerate(text)}  # 80 s of song
    lines = [tokenize(ch) for ch in text]
    for line in lines:  # rough prior, off by up to 1 s
        line[0].start, line[0].end = truth[line[0].text] + 0.7, truth[line[0].text] + 0.9
    eng = EdgeBiasedAligner(truth)
    missing = align_overlapping(eng, np.zeros(16000 * 84, dtype=np.float32), lines, win=30, hop=15)
    assert missing == 0
    assert all(abs(line[0].start - truth[line[0].text]) < 1e-6 for line in lines)
    assert eng.calls[0] == (0.0, 30.0) and eng.calls[1][0] == 15.0


def test_estimate_spans_interpolates_untimed_lines():
    lines = [timed("一二", 0.0), tokenize("三四"), timed("五六", 200.0)]
    est = estimate_spans(lines, 250.0)
    assert est[0][0] == 0.0 and abs(est[1][0] - 0.95) < 1e-6 and est[1][1] == 200.0


def test_estimate_from_activity_spreads_by_length():
    active = np.zeros(1000, dtype=bool)
    active[100:300] = True  # 1 s .. 3 s
    active[600:800] = True  # 6 s .. 8 s
    lines = [tokenize("一二三四"), tokenize("五六七八")]
    est = estimate_from_activity(lines, active)
    assert abs(est[0][0] - 1.0) < 0.02 and abs(est[1][0] - 6.0) < 0.02


def test_flag_order():
    lines = [timed("一二", 10.0), timed("三四", 5.0), timed("五六", 12.0)]
    assert flag_order(lines) == 1
    assert "order_violation" in lines[1][0].flags


def test_assign_times_maps_words_to_units():
    line = tokenize("Don't 見知らぬ")
    _assign_times(line, ["Don't", "見知らぬ"], [(1.0, 1.5), (2.0, 3.0)], offset=10.0)
    assert (line[0].start, line[0].end) == (11.0, 11.5)
    assert line[1].start == 12.0 and line[-1].end == 13.0
    assert line[2].start < line[3].start


def test_overlapping_output_is_monotonic():
    class Backwards:
        def align_window(self, wav, offset, lines):
            for line in lines:
                for k, t in enumerate(line):
                    # first window says 9 s, later windows put the next token earlier
                    t.start = offset + 9.0 - k * 2
                    t.end = t.start + 0.5

    lines = [timed("一二", 8.0, 1.0)]
    align_overlapping(Backwards(), np.zeros(16000 * 20, dtype=np.float32), lines, win=20, hop=10)
    starts = [t.start for t in lines[0]]
    assert starts == sorted(starts) and any("time_interpolated" in t.flags for t in lines[0])


def test_monotonic_pass_ignores_single_outlier():
    from lyrics_pipeline.aligner import _make_monotonic

    toks = timed("一二三四五六", 0.0, 1.0)
    toks[2].start, toks[2].end = 30.0, 30.5  # one wild estimate
    _make_monotonic(toks)
    assert [t.start for t in toks] == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    assert "time_interpolated" in toks[2].flags and not toks[3].flags
