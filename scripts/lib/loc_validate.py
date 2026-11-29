"""Localization output validators shared by merge, verify and tests."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

from .constants import POS_ENUM
from .io import read_json
from .ko_rules import gloss_errors, hun_errors, note_errors

PINYIN_NUMERIC_RE = re.compile(r"^[a-z]+[1-5]$")
COMPAT_RE = re.compile(r"[豈-﫿]")

HANZI_LOC_KEYS = {"readings", "traditional_variants", "examples", "has_meaning_divergence_ko_zh"}
HANZI_TRAD_ONLY_KEYS = {"hun_eum_ko", "distinction_note_ko"}
READING_KEYS = {"pinyin", "pinyin_numeric", "modern_meanings_ko", "pos", "usage_note_ko"}
EXAMPLE_KEYS = {"word", "trad_word", "pinyin", "meaning_ko"}
TV_KEYS = {"hun_eum_ko", "distinction_note_ko"}
WORDS_LOC_KEYS = {"meanings_ko", "usage_note_ko"}

# Exact word pairs in the pinned CC-CEDICT where a character classified by
# Unihan as traditional-only is also used in the simplified spelling.
SHARED_SPELLINGS = read_json(Path(__file__).with_name("cedict_shared_spellings.json"))
# 幺 is also the name of radical 52 in both writing systems.
# Taiwan MOE 國語小字典 部首字音讀表 and PRC MOE GF 0011-2009, §5.2.
SHARED_SPELLINGS["幺"] = "幺"
# Palace Museum, collection 新00018833; Heyang County Gazetteer, 瀵泉.
SHARED_SPELLINGS.update({"车軎": "車軎", "瀵泉": "瀵泉"})


def has_compat_ideograph(s: str) -> bool:
    return bool(COMPAT_RE.search(s or ""))


def validate_reading(r: Any, where: str) -> List[str]:
    if not isinstance(r, dict):
        return [f"{where}: reading must be an object"]
    errs = []
    extra = set(r) - READING_KEYS
    missing = {"pinyin", "pinyin_numeric", "modern_meanings_ko"} - set(r)
    if extra:
        errs.append(f"{where}: unexpected reading keys {sorted(extra)}")
    if missing:
        errs.append(f"{where}: missing reading keys {sorted(missing)}")
        return errs
    if not isinstance(r["pinyin"], str) or not r["pinyin"].strip():
        errs.append(f"{where}: empty pinyin")
    if not isinstance(r["pinyin_numeric"], str) or not PINYIN_NUMERIC_RE.match(r["pinyin_numeric"]):
        errs.append(f"{where}: bad pinyin_numeric {r.get('pinyin_numeric')!r}")
    mm = r["modern_meanings_ko"]
    if not isinstance(mm, list) or not (1 <= len(mm) <= 8):
        errs.append(f"{where}: modern_meanings_ko must have 1..8 items")
    else:
        for g in mm:
            errs += [f"{where}: {e}" for e in gloss_errors(g)]
    pos = r.get("pos", [])
    if not isinstance(pos, list) or any(p not in POS_ENUM for p in pos):
        errs.append(f"{where}: POS outside enum {pos!r}")
    errs += [f"{where}: {e}" for e in note_errors(r.get("usage_note_ko"))]
    return errs


def validate_example(ex: Any, char: str, category: str, where: str, trad_only_chars: Optional[Set[str]] = None) -> List[str]:
    if not isinstance(ex, dict):
        return [f"{where}: example must be an object"]
    errs = []
    if set(ex) != EXAMPLE_KEYS:
        errs.append(f"{where}: example keys must be {sorted(EXAMPLE_KEYS)}, got {sorted(ex)}")
        return errs
    word, trad = ex["word"], ex["trad_word"]
    if not isinstance(word, str) or not word or not isinstance(trad, str) or not trad:
        return [f"{where}: empty word/trad_word"]
    if has_compat_ideograph(word) or has_compat_ideograph(trad):
        errs.append(f"{where}: compatibility ideograph in example")
    if not isinstance(ex["pinyin"], str) or not ex["pinyin"].strip():
        errs.append(f"{where}: empty example pinyin")
    if category == "traditional_only":
        if char not in trad:
            errs.append(f"{where}: traditional_only char {char} not in trad_word {trad}")
        if char in word and SHARED_SPELLINGS.get(word) != trad:
            errs.append(f"{where}: traditional_only char {char} must not be in simplified word {word}")
    else:
        if char not in word:
            errs.append(f"{where}: char {char} not in example word {word}")
    if trad_only_chars and SHARED_SPELLINGS.get(word) != trad:
        bad = [c for c in word if c in trad_only_chars]
        if bad:
            errs.append(f"{where}: example word {word} contains traditional_only chars {bad}")
    errs += [f"{where}: {e}" for e in gloss_errors(ex["meaning_ko"])]
    return errs


def validate_hanzi_loc(item: Dict[str, Any], loc: Any, trad_only_chars: Optional[Set[str]] = None) -> List[str]:
    """Validate one ``loc_NNN.json`` entry against its batch input ``item``."""
    ch = item["char"]
    cat = item["category"]
    where = f"{ch}"
    if not isinstance(loc, dict):
        return [f"{where}: loc entry must be an object"]
    errs: List[str] = []
    required = set(HANZI_LOC_KEYS)
    allowed = set(HANZI_LOC_KEYS) | {"verified_human"}
    if cat == "traditional_only":
        required |= HANZI_TRAD_ONLY_KEYS
        allowed |= HANZI_TRAD_ONLY_KEYS
    missing = required - set(loc)
    extra = set(loc) - allowed
    if missing:
        errs.append(f"{where}: missing keys {sorted(missing)}")
    if extra:
        errs.append(f"{where}: unexpected keys {sorted(extra)}")
    if missing:
        return errs
    readings = loc["readings"]
    if not isinstance(readings, list) or not (1 <= len(readings) <= 6):
        errs.append(f"{where}: readings must have 1..6 items")
    else:
        for i, r in enumerate(readings):
            errs += validate_reading(r, f"{where}.readings[{i}]")
    tv = loc["traditional_variants"]
    if not isinstance(tv, dict):
        errs.append(f"{where}: traditional_variants must be an object")
    else:
        expected = set() if cat == "traditional_only" else {c["trad"] for c in item.get("traditional_candidates", [])}
        if set(tv) != expected:
            errs.append(f"{where}: traditional_variants keys {sorted(tv)} != candidates {sorted(expected)}")
        for t, v in tv.items():
            if has_compat_ideograph(t):
                errs.append(f"{where}: compatibility ideograph key {t!r}")
            if not isinstance(v, dict) or set(v) - TV_KEYS or "hun_eum_ko" not in v:
                errs.append(f"{where}.tv[{t}]: must be {{hun_eum_ko, distinction_note_ko}}")
                continue
            errs += [f"{where}.tv[{t}]: {e}" for e in hun_errors(v["hun_eum_ko"])]
            errs += [f"{where}.tv[{t}]: {e}" for e in note_errors(v.get("distinction_note_ko"))]
    exs = loc["examples"]
    if not isinstance(exs, list) or not (1 <= len(exs) <= 4):
        errs.append(f"{where}: examples must have 1..4 items")
    else:
        for i, ex in enumerate(exs):
            errs += validate_example(ex, ch, cat, f"{where}.examples[{i}]", trad_only_chars)
    if not isinstance(loc["has_meaning_divergence_ko_zh"], bool):
        errs.append(f"{where}: has_meaning_divergence_ko_zh must be bool")
    if cat == "traditional_only":
        errs += [f"{where}: {e}" for e in hun_errors(loc["hun_eum_ko"])]
        if loc["distinction_note_ko"] is None:
            errs.append(f"{where}: distinction_note_ko must be non-null for traditional_only")
        else:
            errs += [f"{where}: {e}" for e in note_errors(loc["distinction_note_ko"])]
    return errs


def validate_words_loc(item: Dict[str, Any], loc: Any) -> List[str]:
    where = item["entry"]
    if not isinstance(loc, dict):
        return [f"{where}: loc entry must be an object"]
    errs = []
    if set(loc) != WORDS_LOC_KEYS:
        return [f"{where}: keys must be {sorted(WORDS_LOC_KEYS)}, got {sorted(loc)}"]
    mm = loc["meanings_ko"]
    if not isinstance(mm, list) or not (1 <= len(mm) <= 8):
        errs.append(f"{where}: meanings_ko must have 1..8 items")
    else:
        for g in mm:
            errs += [f"{where}: {e}" for e in gloss_errors(g)]
    errs += [f"{where}: {e}" for e in note_errors(loc["usage_note_ko"])]
    return errs


def validate_key_set(items: Iterable[str], loc_keys: Iterable[str]) -> List[str]:
    items = list(items)
    loc_keys = list(loc_keys)
    errs = []
    for k in loc_keys:
        if has_compat_ideograph(k):
            errs.append(f"compatibility ideograph key {k!r} (U+{ord(k[0]):04X})")
    a, b = set(items), set(loc_keys)
    if a != b:
        if a - b:
            errs.append(f"missing keys: {sorted(a - b)[:20]}")
        if b - a:
            errs.append(f"unexpected keys: {sorted(b - a)[:20]}")
    return errs
