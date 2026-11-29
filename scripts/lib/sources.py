"""Source loaders.

All SSOT loaders (hanzi, handwritten, words, Anki) read **only** under
``raw_data/HSK-3.0/New HSK (2025)/``. drkameleon is used as a word/example index
only — its ``level`` field is never read.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .constants import BANDS, SSOT_DIRNAME
from .io import read_lines_utf8


def ssot_root(data_dir: Path) -> Path:
    return Path(data_dir) / "HSK-3.0" / SSOT_DIRNAME


def _band_file(band: str) -> str:
    return band  # "1".."6" or "7-9"


# ---------------------------------------------------------------- hanzi

def load_ssot_hanzi(data_dir: Path) -> List[Dict[str, Any]]:
    """Return ``[{char, hsk_band, hsk_level, is_handwritten}]`` in SSOT band/file order."""
    root = ssot_root(data_dir)
    handwritten = load_handwritten(data_dir)
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for band in BANDS:
        p = root / "HSK Hanzi" / f"HSK_Level_{_band_file(band)}_hanzi.txt"
        if not p.exists():
            raise FileNotFoundError(f"Missing SSOT hanzi file: {p}")
        for ch in read_lines_utf8(p):
            if len(ch) != 1 or ch in seen:
                continue
            seen.add(ch)
            lvl = 7 if band == "7-9" else int(band)
            out.append({"char": ch, "hsk_band": band, "hsk_level": lvl, "is_handwritten": ch in handwritten})
    return out


def load_handwritten(data_dir: Path) -> set:
    root = ssot_root(data_dir) / "HSK Handwritten"
    names = ["HSK_Level_1-2_handwritten.txt"] + [f"HSK_Level_{n}_handwritten.txt" for n in (3, 4, 5, 6)] + [
        "HSK_Level_7-9_handwritten.txt"
    ]
    out: set = set()
    for n in names:
        p = root / n
        if not p.exists():
            raise FileNotFoundError(f"Missing SSOT handwritten file: {p}")
        for ch in read_lines_utf8(p):
            if len(ch) == 1:
                out.add(ch)
    return out


# ---------------------------------------------------------------- words

def load_ssot_words(data_dir: Path) -> List[Dict[str, Any]]:
    """Return unique raw entries in band/line order of first occurrence.

    ``[{entry, levels: [band,...], hsk_band, order}]`` — ``levels`` in band order.
    """
    root = ssot_root(data_dir) / "HSK Words"
    by_entry: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for band in BANDS:
        p = root / f"HSK_Level_{_band_file(band)}_words.txt"
        if not p.exists():
            raise FileNotFoundError(f"Missing SSOT words file: {p}")
        for tok in read_lines_utf8(p):
            if tok not in by_entry:
                by_entry[tok] = {"entry": tok, "levels": [], "hsk_band": band}
                order.append(tok)
            if band not in by_entry[tok]["levels"]:
                by_entry[tok]["levels"].append(band)
    return [by_entry[t] for t in order]


_LI_RE = re.compile(r"<li>(.*?)</li>", re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def load_numbered_senses(data_dir: Path) -> Dict[str, Tuple[str, str]]:
    """Read the 2025 syllabus rows before Anki collapsed numbered homographs."""
    rows = {}
    for path in sorted((ssot_root(data_dir) / "HSK Words" / "temp").glob("HSK_Level_*_words.txt")):
        for line in read_lines_utf8(path):
            cols = line.split("\t")
            if len(cols) >= 5 and re.search(r"[0-9]$", cols[2]):
                rows[cols[2]] = (cols[3], cols[4])
    return rows


def parse_anki_meanings(html_text: str) -> List[str]:
    out = []
    for m in _LI_RE.findall(html_text or ""):
        t = html.unescape(_TAG_RE.sub("", m)).strip()
        if t and t not in out:
            out.append(t)
    return out


def load_anki(data_dir: Path) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """``{band: {simplified: [row,...]}}`` from ``Anki xiehanzi/HSK_Level_<band>.txt``."""
    root = ssot_root(data_dir) / "Anki xiehanzi"
    out: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for band in BANDS:
        p = root / f"HSK_Level_{_band_file(band)}.txt"
        if not p.exists():
            raise FileNotFoundError(f"Missing SSOT Anki file: {p}")
        idx: Dict[str, List[Dict[str, Any]]] = {}
        for line in read_lines_utf8(p):
            cols = line.split("\t")
            if len(cols) < 6:
                continue
            row = {
                "simplified": cols[0].strip(),
                "traditional": cols[1].strip(),
                "pinyin": cols[2].strip(),
                "level_raw": cols[4].strip(),
                "pos_zh": cols[5].strip(),
                "meanings_en": parse_anki_meanings(cols[7] if len(cols) > 7 else ""),
            }
            idx.setdefault(row["simplified"], []).append(row)
        out[band] = idx
    return out


# ---------------------------------------------------------------- MMAH

def load_mmah(data_dir: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    base = Path(data_dir) / "makemeahanzi"
    graphics: Dict[str, Any] = {}
    dictionary: Dict[str, Any] = {}
    for name, target in (("graphics.txt", graphics), ("dictionary.txt", dictionary)):
        p = base / name
        if not p.exists():
            raise FileNotFoundError(f"Missing Make Me a Hanzi file: {p}")
        with p.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    obj = json.loads(line)
                    target[obj["character"]] = obj
    return graphics, dictionary


# ---------------------------------------------------------------- drkameleon

def load_drkameleon(data_dir: Path) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Dict[str, Any]]]:
    """Return ``(char → words sorted by frequency, word → record)``. ``level`` is never read."""
    p = Path(data_dir) / "drkameleon" / "complete.json"
    char_to_words: Dict[str, List[Dict[str, Any]]] = {}
    by_word: Dict[str, Dict[str, Any]] = {}
    if not p.exists():
        return char_to_words, by_word
    for entry in json.loads(p.read_text(encoding="utf-8")):
        word = entry.get("simplified", "")
        forms = entry.get("forms") or []
        if not word or not forms:
            continue
        f0 = forms[0]
        tr = f0.get("transcriptions", {})
        rec = {
            "word": word,
            "trad_word": f0.get("traditional", word),
            "pinyin": tr.get("pinyin", ""),
            "pinyin_numeric": tr.get("numeric", ""),
            "meanings_en": f0.get("meanings", []),
            "pos": entry.get("pos", []),
            "frequency": entry.get("frequency") or 999999,
        }
        by_word.setdefault(word, rec)
        for ch in set(word):
            char_to_words.setdefault(ch, []).append(rec)
    for lst in char_to_words.values():
        lst.sort(key=lambda r: (r["frequency"], r["word"]))
    return char_to_words, by_word


# ---------------------------------------------------------------- CEDICT

@dataclass
class Cedict:
    by_simp: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    t2s: Dict[str, List[str]] = field(default_factory=dict)  # single traditional char → simplified chars
    compound_t2s: Dict[str, str] = field(default_factory=dict)
    by_trad_char: Dict[str, List[str]] = field(default_factory=dict)  # trad char → simplified words containing it


def cedict_path(data_dir: Path) -> Path:
    return Path(data_dir) / "HSK-3.0" / "Scripts and data" / "all_cedict.json"


def load_cedict(data_dir: Path) -> Cedict:
    p = cedict_path(data_dir)
    c = Cedict()
    if not p.exists():
        return c
    data = json.loads(p.read_text(encoding="utf-8"))
    spellings = {}
    for simp, e in data.items():
        trad = e.get("traditional") or simp
        c.by_simp[simp] = e
        if len(simp) == 1 and len(trad) == 1:
            lst = c.t2s.setdefault(trad, [])
            if simp not in lst:
                lst.append(simp)
        if len(simp) >= 2 and len(trad) == len(simp):
            for tc, sc in set(zip(trad, simp)):
                if tc != sc:
                    counts = spellings.setdefault(tc, {})
                    counts[sc] = counts.get(sc, 0) + 1
                    c.by_trad_char.setdefault(tc, []).append(simp)
    # Infer a missing headword only from two distinct compounds which agree.
    for tc, counts in spellings.items():
        if len(counts) == 1:
            sc, count = next(iter(counts.items()))
            if count >= 2:
                c.compound_t2s[tc] = sc
    return c


def cedict_numeric_to_marks(numeric: str) -> str:
    from .pinyin import numeric_to_marks

    return numeric_to_marks(numeric).replace(" ", "")


def cedict_definitions(entry: Dict[str, Any]) -> List[Dict[str, str]]:
    out = []
    for py, d in (entry.get("definitions") or {}).items():
        out.append({"pinyin": cedict_numeric_to_marks(py), "definition_en": d.strip().rstrip(";").strip()})
    return out


# ---------------------------------------------------------------- freq

def freq_sim_path(data_dir: Path) -> Path:
    return Path(data_dir) / "HSK-3.0" / "Scripts and data" / "freq_sim.txt"


def load_freq_sim(data_dir: Path) -> Dict[str, int]:
    out: Dict[str, int] = {}
    p = freq_sim_path(data_dir)
    if not p.exists():
        return out
    for line in read_lines_utf8(p):
        cols = line.split("\t")
        if len(cols) >= 2 and len(cols[1]) == 1 and cols[0].isdigit():
            out.setdefault(cols[1], int(cols[0]))
    return out


def unihan_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "unihan"


def audio_dir(data_dir: Path) -> Path:
    return ssot_root(data_dir) / "Audio"
