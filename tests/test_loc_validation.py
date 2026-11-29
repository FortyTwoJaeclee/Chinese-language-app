import copy

from conftest import fake_hanzi_loc
from lib.loc_validate import validate_hanzi_loc, validate_key_set, validate_words_loc


def _item(rec):
    return {"char": rec["char"], "category": rec["category"],
            "traditional_candidates": [{"trad": t["trad"], "unihan_khangul": t["unihan_khangul"]}
                                       for t in rec["traditional_variants"]]}


def _rec(master, ch):
    return next(r for r in master["characters"] if r["char"] == ch)


def test_valid_entries_pass(mini_master):
    for r in mini_master["characters"]:
        assert validate_hanzi_loc(_item(r), fake_hanzi_loc(r)) == [], r["char"]


def test_error_classes(mini_master):
    r = _rec(mini_master, "发")
    good = fake_hanzi_loc(r)
    cases = []
    x = copy.deepcopy(good); del x["examples"]; cases.append((x, "missing"))
    x = copy.deepcopy(good); x["extra"] = 1; cases.append((x, "unexpected"))
    x = copy.deepcopy(good); x["traditional_variants"].pop("髮"); cases.append((x, "candidates"))
    x = copy.deepcopy(good); x["readings"][0]["pinyin_numeric"] = "fa"; cases.append((x, "pinyin_numeric"))
    x = copy.deepcopy(good); x["readings"][0]["modern_meanings_ko"] = []; cases.append((x, "1..8"))
    x = copy.deepcopy(good); x["readings"][0]["pos"] = ["noun"]; cases.append((x, "POS"))
    x = copy.deepcopy(good); x["examples"][0]["word"] = "头"; cases.append((x, "not in example word"))
    x = copy.deepcopy(good); x["examples"][0]["meaning_ko"] = "hair"; cases.append((x, "GLOSS"))
    x = copy.deepcopy(good); x["examples"] = []; cases.append((x, "1..4"))
    x = copy.deepcopy(good); x["has_meaning_divergence_ko_zh"] = "no"; cases.append((x, "bool"))
    x = copy.deepcopy(good); x["traditional_variants"]["發"]["hun_eum_ko"] = "TODO"; cases.append((x, "HUN"))
    for loc, needle in cases:
        errs = validate_hanzi_loc(_item(r), loc)
        assert errs and any(needle in e for e in errs), (needle, errs)


def test_traditional_only_rules(mini_master):
    r = _rec(mini_master, "髮")
    good = fake_hanzi_loc(r)
    assert validate_hanzi_loc(_item(r), good) == []
    x = copy.deepcopy(good); x["distinction_note_ko"] = None
    assert any("non-null" in e for e in validate_hanzi_loc(_item(r), x))
    x = copy.deepcopy(good); x["examples"][0]["trad_word"] = "发"
    assert any("not in trad_word" in e for e in validate_hanzi_loc(_item(r), x))
    x = copy.deepcopy(good); x["examples"][0]["word"] = "髮"
    assert any("must not be in simplified word" in e for e in validate_hanzi_loc(_item(r), x))
    x = copy.deepcopy(good); x["traditional_variants"] = {"髮": {"hun_eum_ko": "터럭 발"}}
    assert any("candidates" in e for e in validate_hanzi_loc(_item(r), x))


def test_word_must_not_contain_traditional_only_char(mini_master):
    r = _rec(mini_master, "发")
    loc = fake_hanzi_loc(r)
    loc["examples"][0] = {"word": "發发", "trad_word": "發發", "pinyin": "fā", "meaning_ko": "뜻"}
    errs = validate_hanzi_loc(_item(r), loc, trad_only_chars={"發"})
    assert any("traditional_only chars" in e for e in errs)


def test_key_set_and_compat_ideographs():
    assert validate_key_set(["爱"], ["爱"]) == []
    assert validate_key_set(["爱", "边"], ["爱"])
    assert validate_key_set(["爱"], ["爱", "边"])
    errs = validate_key_set(["不"], ["不"])  # U+F967 compatibility 不
    assert any("compatibility" in e for e in errs)


def test_words_loc():
    item = {"entry": "点1"}
    assert validate_words_loc(item, {"meanings_ko": ["조금"], "usage_note_ko": None}) == []
    assert validate_words_loc(item, {"meanings_ko": [], "usage_note_ko": None})
    assert validate_words_loc(item, {"meanings_ko": ["a bit"], "usage_note_ko": None})
    assert validate_words_loc(item, {"meanings_ko": ["조금"]})
    assert validate_words_loc(item, {"meanings_ko": ["조금"] * 9, "usage_note_ko": None})


def test_attested_shared_spelling_requires_the_exact_pair():
    from lib.loc_validate import validate_example
    example = {"word": "玛瑙", "trad_word": "瑪瑙", "pinyin": "mǎnǎo", "meaning_ko": "마노"}
    assert validate_example(example, "瑙", "traditional_only", "test", {"瑙"}) == []
    assert validate_example(dict(example, word="瑪瑙"), "瑙", "traditional_only", "test", {"瑙"})
