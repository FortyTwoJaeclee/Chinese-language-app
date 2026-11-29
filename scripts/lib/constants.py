"""Project-wide constants: expected totals, chunk plan, audio and POS rules."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

SCHEMA_VERSION = "2.0.0"
SSOT_SOURCE = "krmanik/HSK-3.0 (New HSK 2025)"
HSK_STANDARD = "HSK 3.0 (2025)"
WORDS_SOURCE = "krmanik/HSK-3.0 New HSK (2025) HSK Words + Anki xiehanzi"
SSOT_DIRNAME = "New HSK (2025)"

HSK30_COMMIT = "6d52713bac89a74917a26363e1963be1c79d2265"
UNIHAN_VERSION = "18.0.0"
UNIHAN_URL = f"https://www.unicode.org/Public/{UNIHAN_VERSION}/ucd/Unihan.zip"

COORDINATE_SYSTEM = {
    "origin": "top-left",
    "width": 1024,
    "height": 1024,
    "y_axis_inverted_from_raw": True,
    "raw_transform_formula": "y_norm = 900 - y_raw",
}
VIEWBOX = "0 0 1024 1024"
GEOM_MIN, GEOM_MAX = -50, 1074

BANDS: List[str] = ["1", "2", "3", "4", "5", "6", "7-9"]
BAND_LEVEL: Dict[str, int] = {"1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7-9": 7}
LEVEL_BAND: Dict[int, str] = {v: k for k, v in BAND_LEVEL.items()}

# Hanzi counts per SSOT band (New HSK 2025).
HANZI_BAND_COUNTS: Dict[str, int] = {"1": 246, "2": 125, "3": 284, "4": 441, "5": 431, "6": 413, "7-9": 1148}
HANDWRITTEN_COUNTS: Dict[str, int] = {"1": 95, "2": 5, "3": 150, "4": 150, "5": 150, "6": 150, "7-9": 500}
V1_LEVEL_COUNTS: Dict[int, int] = {1: 246, 2: 125, 3: 284, 4: 441, 5: 431, 6: 413}

TOTAL_HANZI = 9574
TOTAL_HSK = 3088
TOTAL_EXT_SIMP = 4384
TOTAL_TRAD_ONLY = 2102
CATEGORY_COUNTS: Dict[str, int] = {"hsk": TOTAL_HSK, "ext_simp": TOTAL_EXT_SIMP, "traditional_only": TOTAL_TRAD_ONLY}
CATEGORIES: List[str] = ["hsk", "ext_simp", "traditional_only"]
CATEGORY_LABEL_KO: Dict[str, str] = {
    "hsk": "HSK 한자 (1~9급)",
    "ext_simp": "확장 간체자",
    "traditional_only": "번체 전용",
}

TOTAL_WORDS = 10940
WORD_BAND_COUNTS: Dict[str, int] = {"1": 300, "2": 199, "3": 494, "4": 994, "5": 1589, "6": 1786, "7-9": 5578}
TOTAL_WORD_HEADWORDS = 10896

EXPECTED_ONE_TO_N = {"hsk_1_6": 125, "hsk": 171, "ext_simp": 24}
EXPECTED_DROPPED_SELF_LOC = 163

CHUNK_MAX_BYTES = 3 * 1024 * 1024  # 3,145,728


def _chunk_plan() -> List[Dict]:
    plan: List[Dict] = []
    for lvl in range(1, 7):
        plan.append({
            "key": f"hsk_{lvl}", "file": f"data/hsk_level_{lvl}.json", "category": "hsk",
            "hsk_level": lvl, "hsk_band": str(lvl), "part": None, "parts": None,
            "count": HANZI_BAND_COUNTS[str(lvl)], "label_ko": f"HSK {lvl}급",
        })
    for p, n in enumerate([400, 400, 348], start=1):
        plan.append({
            "key": f"hsk_7_9_p{p}", "file": f"data/hsk_level_7_9_part{p}.json", "category": "hsk",
            "hsk_level": 7, "hsk_band": "7-9", "part": p, "parts": 3,
            "count": n, "label_ko": f"HSK 7-9급 ({p}/3)",
        })
    for p in range(1, 10):
        plan.append({
            "key": f"ext_p{p:02d}", "file": f"data/ext_simp_part{p:02d}.json", "category": "ext_simp",
            "hsk_level": None, "hsk_band": None, "part": p, "parts": 9,
            "count": 500 if p < 9 else 384, "label_ko": f"확장 간체자 파트 {p}/9",
        })
    for p in range(1, 6):
        plan.append({
            "key": f"trad_p{p:02d}", "file": f"data/trad_only_part{p:02d}.json", "category": "traditional_only",
            "hsk_level": None, "hsk_band": None, "part": p, "parts": 5,
            "count": 430 if p < 5 else TOTAL_TRAD_ONLY - 4 * 430, "label_ko": f"번체 전용 파트 {p}/5",
        })
    first = 1
    for c in plan:
        c["id_first"] = first
        c["id_last"] = first + c["count"] - 1
        first = c["id_last"] + 1
    return plan


CHUNK_PLAN: List[Dict] = _chunk_plan()
assert CHUNK_PLAN[-1]["id_last"] == TOTAL_HANZI


def word_chunk_plan(split_7_9: bool = False) -> List[Dict]:
    plan: List[Dict] = []
    for lvl in range(1, 7):
        plan.append({
            "key": f"words_{lvl}", "file": f"words/words_level_{lvl}.json", "hsk_level": lvl,
            "hsk_band": str(lvl), "part": None, "parts": None, "label_ko": f"HSK {lvl}급 어휘",
        })
    if split_7_9:
        for p in (1, 2):
            plan.append({
                "key": f"words_7_9_p{p}", "file": f"words/words_level_7_9_part{p}.json", "hsk_level": 7,
                "hsk_band": "7-9", "part": p, "parts": 2, "label_ko": "HSK 7-9급 어휘",
            })
    else:
        plan.append({
            "key": "words_7_9", "file": "words/words_level_7_9.json", "hsk_level": 7,
            "hsk_band": "7-9", "part": None, "parts": None, "label_ko": "HSK 7-9급 어휘",
        })
    return plan


# ---- Audio (§2.6) ----
DENY_NATIVE = frozenset({"地", "得"})
SENSE_AUDIO_OVERRIDES: Dict[str, str] = {"地": "地__de5", "得": "得__de5"}
RADICAL_EQUIV: Dict[str, str] = {
    "⺀": "冫", "⺈": "刀", "⺊": "卜", "⺌": "小", "⺍": "小",
    "⺗": "心", "⺮": "竹", "⺳": "网", "⺼": "肉",
}
EXPECTED_AUDIO_FILES = 18969
AUDIO_MIN_BYTES = 500
TTS_VOICE = "zh-CN-XiaoxiaoNeural"
AUDIO_KEY_RE = r"^[⺀-⿟㐀-䶿一-鿿]+(__[a-z]+[1-5])?$"

# ---- POS (§2.1/§2.2) ----
POS_ENUM: Tuple[str, ...] = (
    "n", "v", "adj", "adv", "mw", "num", "pron", "prep", "conj",
    "part", "aux", "intj", "onom", "pref", "suf", "phr",
)
POS_ALIASES: Dict[str, str] = {
    "m": "mw", "measure": "mw", "int": "intj", "interj": "intj", "prefix": "pref", "suffix": "suf",
}
POS_ZH_MAP: Dict[str, List[str]] = {
    "名": ["n"], "动": ["v"], "形": ["adj"], "副": ["adv"], "量": ["mw"], "数": ["num"],
    "数量": ["num", "mw"], "代": ["pron"], "介": ["prep"], "连": ["conj"], "助": ["part"],
    "叹": ["intj"], "拟声": ["onom"], "前缀": ["pref"], "后缀": ["suf"],
}


def normalize_pos(pos: Optional[List[str]]) -> List[str]:
    out: List[str] = []
    for p in pos or []:
        q = POS_ALIASES.get(p, p)
        if q not in out:
            out.append(q)
    return out
