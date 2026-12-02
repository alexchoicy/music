import json

from lyrics_pipeline.evaluate import error_rate, text_metrics, timing_metrics
from lyrics_pipeline.lyrics import TimedLine, anchor, fill_repeats, lines_to_tokens, parse_lyrics
from lyrics_pipeline.output import fmt_time, segment_lines, write_outputs
from lyrics_pipeline.text import tokenize


def test_parse_lrc_and_txt(tmp_path):
    lrc = tmp_path / "a.lrc"
    lrc.write_text("[ar:X]\n[00:12.50]第一行\n[00:05.00][01:05.00]副歌\n\n[Chorus]\n", encoding="utf-8")
    lines = parse_lyrics(lrc)
    assert [(l.time, l.text) for l in lines] == [(5.0, "副歌"), (12.5, "第一行"), (65.0, "副歌")]
    txt = tmp_path / "b.txt"
    txt.write_text("[Verse 1]\nhello world\n\n(Chorus)\nla la\n", encoding="utf-8")
    assert [l.text for l in parse_lyrics(txt)] == ["hello world", "la la"]


def test_error_rate_counts():
    r = error_rate(list("abcd"), list("abxde"))
    assert r["sub"] == 1 and r["ins"] == 1 and r["rate"] == 0.5


def test_text_metrics_fold_traditional_simplified():
    assert text_metrics("誘惑的街", "诱惑的街", "Cantonese")["mer"]["rate"] == 0.0
    m = text_metrics("見知らぬ", "みしらぬ", "Japanese")
    assert m["mer"]["rate"] > 0 and m["reading_cer"]["rate"] == 0.0


def test_timing_metrics():
    ref = [TimedLine(1.0, "一二三"), TimedLine(5.0, "四五六")]
    hyp = tokenize("一二三四五六")
    for i, t in enumerate(hyp):
        t.start = [1.2, 1.5, 1.8, 5.6, 5.9, 6.2][i]
    m = timing_metrics(ref, hyp, "Chinese")
    assert m["evaluated"] == 2 and abs(m["mean_abs"] - 0.4) < 1e-6 and m["within_0.5s"] == 0.5


def test_anchor_and_fill_repeat():
    lyric = lines_to_tokens([TimedLine(None, "君を愛してる"), TimedLine(None, "今日は晴れ")])
    asr = tokenize("君を愛してる。今日は晴れ。君を愛してる")
    for i, t in enumerate(asr):
        t.start, t.end = i * 1.0, i * 1.0 + 0.9
    stats = anchor(lyric, asr)
    assert stats["lyric_coverage"] == 1.0
    out, report = fill_repeats(lyric, asr, stats["unmatched_asr_spans"], min_units=5)
    assert len(out) == 3 and "inserted_repeat" in out[2][0].flags
    assert report[0]["action"] == "inserted"


def test_segment_and_write(tmp_path):
    toks = tokenize("一二三四五六")
    for i, t in enumerate(toks):
        t.start, t.end = i * 0.5 + (2.0 if i >= 3 else 0), i * 0.5 + 0.4 + (2.0 if i >= 3 else 0)
    lines = segment_lines(toks)
    assert len(lines) == 2
    write_outputs(tmp_path / "x", lines, {"title": "T"})
    lrc = (tmp_path / "x.lrc").read_text(encoding="utf-8").splitlines()
    assert lrc[0] == "[ti:T]" and lrc[2].startswith("[00:00.00]<00:00.00>一")
    assert (tmp_path / "x.txt").read_text(encoding="utf-8") == "一二三\n四五六\n"
    assert json.loads((tmp_path / "x.json").read_text())["lines"][1]["start"] == 3.5
    assert fmt_time(75.456) == "01:15.46"
