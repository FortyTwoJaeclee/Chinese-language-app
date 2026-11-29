import pytest

import build_words as BW
from lib.words import WordsBuildError, audio_key_for, build_word_entries, parse_pos_zh, split_entry


def test_split_entry():
    assert split_entry("点1") == ("点", 1, "点", "点")
    assert split_entry("没（有）") == ("没（有）", None, "没有", "没")
    assert split_entry("有（一）点儿") == ("有（一）点儿", None, "有一点儿", "有点儿")
    assert split_entry("过去2") == ("过去", 2, "过去", "过去")


def test_pos_mapping():
    assert parse_pos_zh("动、（名、量）") == ["v", "n", "mw"]
    assert parse_pos_zh("数量") == ["num", "mw"]
    assert parse_pos_zh("拟声、叹") == ["onom", "intj"]
    assert parse_pos_zh("前缀、后缀") == ["pref", "suf"]
    assert parse_pos_zh("") == []


def test_entries(raw_mini):
    es = {e["entry"]: e for e in build_word_entries(raw_mini)}
    d1 = es["点1"]
    assert (d1["word"], d1["sense"], d1["levels"], d1["hsk_band"], d1["hsk_level"]) == ("点", 1, ["1", "3"], "1", 1)
    assert d1["pos"] == ["mw", "n"] and d1["trad_word"] == "點" and d1["pinyin_numeric"] == "dian3"
    assert es["点2"]["hsk_band"] == "2" and es["点2"]["sense"] == 2
    m = es["没（有）"]
    assert (m["word"], m["alt_forms"]) == ("没有", ["没"])
    y = es["有（一）点儿"]
    assert (y["word"], y["alt_forms"], y["chars"]) == ("有点儿", ["有一点儿"], ["有", "点", "儿"])
    t = es["有时（候）"]
    assert (t["word"], t["alt_forms"]) == ("有时", ["有时候"])
    assert es["地"]["audio_key"] == "地__de5" and es["得"]["audio_key"] == "得__de5"
    assert es["爱"]["audio_key"] == "爱"
    ids = [e["id"] for e in es.values()]
    assert sorted(ids) == list(range(1, len(ids) + 1))
    assert len({(e["word"], e["sense"]) for e in es.values()}) == len(es)


def test_audio_key_rule():
    assert audio_key_for("地", "de") == "地__de5"
    assert audio_key_for("地", "dì") == "地"
    assert audio_key_for("点", "diǎn") == "点"


def test_missing_anki_and_cedict_exits(raw_mini):
    with pytest.raises(WordsBuildError):
        build_word_entries(raw_mini, anki={b: {} for b in ["1", "2", "3", "4", "5", "6", "7-9"]})


def test_build_and_split(tmp_path, raw_mini):
    m = BW.build_master(raw_mini)
    assert m["meta"]["total_words"] == len(m["words"]) and m["meta"]["localized"] == 0
    loc = {w["entry"]: {"meanings_ko": ["뜻"], "usage_note_ko": None} for w in m["words"]}
    m2 = BW.build_master(raw_mini, loc)
    from lib.io import write_json_atomic
    write_json_atomic(tmp_path / "wm.json", m2)
    assert BW.main(["split", "--master", str(tmp_path / "wm.json"), "--pwa-dir", str(tmp_path / "pwa")]) == 0
    import json
    w1 = json.loads((tmp_path / "pwa/words/words_level_1.json").read_text(encoding="utf-8"))
    assert w1["meta"]["chunk_key"] == "words_1" and all(w["hsk_band"] == "1" for w in w1["words"])
    # min-level placement: 点1 (levels 1,3) lives in the band-1 file only.
    w3 = json.loads((tmp_path / "pwa/words/words_level_3.json").read_text(encoding="utf-8"))
    assert "点1" in {w["entry"] for w in w1["words"]} and "点1" not in {w["entry"] for w in w3["words"]}


def test_7_9_auto_split(tmp_path, raw_mini):
    import json
    from lib.io import write_json_atomic

    m = BW.build_master(raw_mini)
    base = next(w for w in m["words"] if w["hsk_band"] == "7-9")
    words = []  # only band 7-9 so other bands are skipped, not oversized
    nid = 100
    for i in range(6):
        words.append(dict(base, id=nid + 1 + i, entry=f"缕{i + 1}", sense=i + 1))
    for w in words:
        w["meanings_ko"] = ["뜻"]
    m["words"] = words
    write_json_atomic(tmp_path / "wm.json", m)
    one = len(json.dumps(BW.chunk_payload({"key": "words_7_9", "hsk_level": 7, "hsk_band": "7-9", "part": None,
                                            "parts": None}, words[-6:]), ensure_ascii=False, separators=(",", ":")).encode())
    assert BW.main(["split", "--master", str(tmp_path / "wm.json"), "--pwa-dir", str(tmp_path / "pwa"),
                    "--max-chunk-bytes", str(one - 10)]) == 0
    p1 = json.loads((tmp_path / "pwa/words/words_level_7_9_part1.json").read_text(encoding="utf-8"))
    p2 = json.loads((tmp_path / "pwa/words/words_level_7_9_part2.json").read_text(encoding="utf-8"))
    assert p1["meta"]["chunk_key"] == "words_7_9_p1" and p2["meta"]["parts"] == 2
    assert len(p1["words"]) + len(p2["words"]) == 6
    assert not (tmp_path / "pwa/words/words_level_7_9.json").exists()
    assert BW.main(["split", "--master", str(tmp_path / "wm.json"), "--pwa-dir", str(tmp_path / "pwa")]) == 0
    assert [p.name for p in (tmp_path / "pwa/words").glob("*.json")] == ["words_level_7_9.json"]


def test_same_band_homographs_keep_source_pos_and_reading(tmp_path, raw_mini):
    import shutil
    from lib.sources import ssot_root

    data = tmp_path / "data"
    shutil.copytree(raw_mini, data)
    src = ssot_root(data) / "HSK Words" / "temp"
    src.mkdir()
    (src / "HSK_Level_2_words.txt").write_text("335\t2\t点2\tdiǎn\t动、量\n", encoding="utf-8")
    words = {r["entry"]: r for r in build_word_entries(data)}
    assert words["点2"]["pos"] == ["v", "mw"]
    assert words["点1"]["pos"] == ["mw", "n"]
