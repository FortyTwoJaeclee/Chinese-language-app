import pytest

from lib.pinyin import marks_to_numeric, numeric_to_marks, pinyin_plain, segment_pinyin

VECTORS = [
    ("ài", "ai"), ("kě'ài", "keai"), ("nǚ'ér", "nver"), ("lǜsè", "lvse"), ("Ā lā bó yǔ", "alaboyu"),
    ("yīdiǎnr", "yidianr"), ("NǙ", "nv"), ("lu:4", "lv"), ("nü3", "nv"), ("", ""),
]


@pytest.mark.parametrize("inp,out", VECTORS)
def test_pinyin_plain_vectors(inp, out):
    assert pinyin_plain(inp) == out


def test_numeric_conversions():
    assert marks_to_numeric("diǎn") == "dian3"
    assert marks_to_numeric("lǜ") == "lv4"
    assert marks_to_numeric("de") == "de5"
    assert numeric_to_marks("ni3 hao3") == "nǐ hǎo"
    assert numeric_to_marks("lv4") == "lǜ"


def test_segment_pinyin():
    assert segment_pinyin("àiqíng", 2) == ["ai4", "qing2"]
    assert segment_pinyin("bú kèqi", 3) == ["bu2", "ke4", "qi5"]
    assert segment_pinyin("yǒudiǎnr", 3) == ["you3", "dian3", "r5"]
    assert segment_pinyin("Xī'ān", 2) == ["xi1", "an1"]
