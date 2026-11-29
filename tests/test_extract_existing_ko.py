import copy

import pytest

import etl_pipeline as E
import extract_existing_ko as X


def test_v1_loc_v2_round_trip(raw_mini, v1_sample):
    loc = X.extract(v1_sample, 1, check_count=False)
    assert set(loc) == {"爱", "边", "后"}
    assert set(loc["边"]["traditional_variants"]) == {"边", "邊"}  # v1 spurious self entry is extracted as-is
    master = E.build_master(raw_mini, loc)
    assert master["meta"]["summary"]["dropped_self_variant_loc"] == 1  # 边→边 ignored
    v2 = {r["char"]: r for r in master["characters"]}
    assert [t["trad"] for t in v2["边"]["traditional_variants"]] == ["邊"]
    assert [t["trad"] for t in v2["后"]["traditional_variants"]] == ["后", "後"]
    assert X.compare(loc, v2) == []
    for ch in loc:
        assert "TODO" not in str(v2[ch]["readings"]) and "TODO" not in str(v2[ch]["traditional_variants"])


def test_compare_detects_altered_gloss(raw_mini, v1_sample):
    loc = X.extract(v1_sample, 1, check_count=False)
    v2 = {r["char"]: r for r in E.build_master(raw_mini, loc)["characters"]}
    bad = copy.deepcopy(v2)
    bad["爱"]["readings"][0]["modern_meanings_ko"][0] = "바뀐 뜻"
    bad["后"]["traditional_variants"][1]["hun_eum_ko"] = "다른 훈"
    errs = X.compare(loc, bad)
    assert any("爱" in e for e in errs) and any("后->後" in e for e in errs)
    bad2 = copy.deepcopy(v2)
    bad2["边"]["examples"][0]["meaning_ko"] = "x"
    assert any("examples" in e for e in X.compare(loc, bad2))


def test_count_and_todo_guards(v1_sample):
    with pytest.raises(SystemExit):
        X.extract(v1_sample, 1, check_count=True)  # 3 != 246
    bad = copy.deepcopy(v1_sample)
    bad["characters"][0]["readings"][0]["modern_meanings_ko"][0] = "TODO: love"
    with pytest.raises(SystemExit):
        X.extract(bad, 1, check_count=False)


def test_catalog_restores_traditional_details_and_numbered_words(mini_pwa, tmp_path):
    import json

    dst = tmp_path / "published"
    X.extract_catalog(mini_pwa / "data/catalog.json", dst)
    hanzi = json.loads((dst / "hanzi.json").read_text())
    words = json.loads((dst / "words.json").read_text())
    assert hanzi["髮"]["hun_eum_ko"] and hanzi["髮"]["distinction_note_ko"]
    assert {"点1", "点2"} <= words.keys()
