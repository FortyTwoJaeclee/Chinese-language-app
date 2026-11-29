import pathlib

from lib.sources import load_anki, load_handwritten, load_ssot_hanzi, load_ssot_words


def test_decoy_2021_files_never_opened(raw_mini, monkeypatch):
    opened = []
    real_open = pathlib.Path.open

    def spy(self, *a, **kw):
        opened.append(str(self))
        return real_open(self, *a, **kw)

    monkeypatch.setattr(pathlib.Path, "open", spy)
    hz = load_ssot_hanzi(raw_mini)
    load_ssot_words(raw_mini)
    load_anki(raw_mini)
    assert opened, "loaders should have opened files"
    assert not [p for p in opened if "2021" in p]
    assert all("New HSK (2025)" in p for p in opened)
    assert "龍" not in {h["char"] for h in hz}


def test_band_order_and_levels(raw_mini):
    hz = load_ssot_hanzi(raw_mini)
    assert [h["char"] for h in hz][:3] == ["爱", "边", "后"]
    last = hz[-1]
    assert last["char"] == "缕" and (last["hsk_level"], last["hsk_band"]) == (7, "7-9")


def test_handwritten_membership(raw_mini):
    hw = load_handwritten(raw_mini)
    assert {"爱", "边", "线", "缕"} <= hw
    hz = {h["char"]: h for h in load_ssot_hanzi(raw_mini)}
    assert hz["爱"]["is_handwritten"] and not hz["后"]["is_handwritten"]


def test_words_levels_first_occurrence(raw_mini):
    ws = {w["entry"]: w for w in load_ssot_words(raw_mini)}
    assert ws["点1"]["levels"] == ["1", "3"] and ws["点1"]["hsk_band"] == "1"
    assert ws["点2"]["hsk_band"] == "2"
    assert "﻿爱" not in ws and "爱" in ws  # BOM stripped
