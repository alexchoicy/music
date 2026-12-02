from lyrics_pipeline.text import detect_script, match_key, render, tokenize, units


def test_units_mixed_scripts():
    assert units("I hate you 見知らぬ誰が") == ["I", "hate", "you", "見", "知", "ら", "ぬ", "誰", "が"]
    assert units("사랑해 baby, 너를!") == ["사", "랑", "해", "baby", "너", "를"]
    assert units("誘惑的街。") == ["誘", "惑", "的", "街"]


def test_tokenize_records_spaces_and_breaks():
    toks = tokenize("사랑해 너를. Don't go")
    assert [t.text for t in toks] == ["사", "랑", "해", "너", "를", "Don't", "go"]
    assert toks[3].space_before and not toks[1].space_before
    assert toks[5].break_before
    assert render(toks) == "사랑해 너를 Don't go"


def test_render_cjk_latin():
    assert render(tokenize("いつもhappy end")) == "いつもhappy end"
    assert render(tokenize("今晚 I love you")) == "今晚 I love you"


def test_match_key_folds_case_width_and_kana():
    assert match_key("Ｈｅｌｌｏ") == match_key("hello")
    assert match_key("カ") == match_key("か")


def test_detect_script():
    assert detect_script("見知らぬ") == "ja"
    assert detect_script("誘惑的街") == "zh"
    assert detect_script("무지개") == "ko"
    assert detect_script("rainbow") == "latin"
