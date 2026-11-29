"""Audio key discovery and primary-pinyin lookup (§2.5/§2.6)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .constants import AUDIO_KEY_RE, RADICAL_EQUIV, SENSE_AUDIO_OVERRIDES
from .io import read_json
from .pinyin import numeric_to_marks

KEY_RE = re.compile(AUDIO_KEY_RE)

HANZI_CHUNK_GLOBS = ("hsk_level_[1-6].json", "hsk_level_7_9_part[0-9].json", "ext_simp_part[0-9][0-9].json",
                     "trad_only_part[0-9][0-9].json")
WORD_CHUNK_GLOBS = ("words_level_[1-6].json", "words_level_7_9.json", "words_level_7_9_part[0-9].json")


def is_valid_key(key: str) -> bool:
    return bool(KEY_RE.match(key))


def audio_filename(key: str) -> str:
    return f"cmn-{key}.mp3"


def sense_key_base(key: str) -> Tuple[str, Optional[str]]:
    """``地__de5`` → (``地``, ``de5``); ``地`` → (``地``, None)."""
    if "__" in key:
        base, num = key.split("__", 1)
        return base, num
    return key, None


def hanzi_chunk_files(pwa_dir: Path) -> List[Path]:
    d = Path(pwa_dir) / "data"
    out: List[Path] = []
    for g in HANZI_CHUNK_GLOBS:
        out += sorted(d.glob(g))
    return out


def word_chunk_files(pwa_dir: Path) -> List[Path]:
    d = Path(pwa_dir) / "words"
    out: List[Path] = []
    for g in WORD_CHUNK_GLOBS:
        out += sorted(d.glob(g))
    return out


def audio_keys_from_pwa(pwa_dir: Path) -> Tuple[List[str], Dict[str, str]]:
    """Keys from pwa chunk files: every hanzi char + every word ``audio_key``.

    Returns (ordered keys, key → primary tone-marked pinyin).
    """
    keys: Dict[str, str] = {}
    for p in hanzi_chunk_files(pwa_dir):
        for c in read_json(p).get("characters", []):
            rd = c.get("readings") or [{}]
            keys.setdefault(c["char"], rd[0].get("pinyin", ""))
    for p in word_chunk_files(pwa_dir):
        for w in read_json(p).get("words", []):
            k = w["audio_key"]
            if k in keys:
                continue
            _, num = sense_key_base(k)
            keys[k] = numeric_to_marks(num) if num else w.get("pinyin", "")
    return list(keys), keys


def audio_keys_from_raw(data_dir: Path) -> Tuple[List[str], Dict[str, str]]:
    """Keys usable during localization: MMAH chars ∪ word headwords ∪ sense overrides."""
    from .sources import load_mmah, unihan_dir
    from .unihan import load_unihan
    from .words import build_word_entries

    graphics, dictionary = load_mmah(data_dir)
    u = load_unihan(unihan_dir(data_dir))
    keys: Dict[str, str] = {}
    for ch in graphics:
        keys[ch] = hanzi_primary_pinyin(ch, dictionary, u.mandarin)
    entries = build_word_entries(data_dir)
    for e in entries:
        k = e["audio_key"]
        if k not in keys:
            _, num = sense_key_base(k)
            keys[k] = numeric_to_marks(num) if num else e["pinyin"]
    return list(keys), keys


def hanzi_primary_pinyin(ch: str, mmah_dict: Dict, mandarin: Dict) -> str:
    py = (mmah_dict.get(ch) or {}).get("pinyin") or []
    if py:
        return py[0]
    if mandarin.get(ch):
        return mandarin[ch][0]
    eq = RADICAL_EQUIV.get(ch)
    if eq:
        py = (mmah_dict.get(eq) or {}).get("pinyin") or mandarin.get(eq) or []
        if py:
            return py[0]
    return ""


def primary_pinyin(key: str, pinyin_map: Dict[str, str]) -> str:
    """Tone-marked primary pinyin of an audio key (sense keys use their numeric suffix)."""
    _, num = sense_key_base(key)
    if num:
        return numeric_to_marks(num)
    return pinyin_map.get(key, "")


def override_keys() -> List[str]:
    return list(SENSE_AUDIO_OVERRIDES.values())
