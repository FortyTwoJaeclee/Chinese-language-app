"""Word-entry construction (§2.2/§3.5), shared by build_words.py, keys.py and tests."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .constants import BAND_LEVEL, POS_ZH_MAP, SENSE_AUDIO_OVERRIDES
from .pinyin import pinyin_plain, segment_pinyin
from .sources import Cedict, cedict_definitions, load_anki, load_numbered_senses, load_ssot_words

ENTRY_RE = re.compile(r"^(.+?)(\d*)$")
BRACKET_GROUP_RE = re.compile(r"（[^）]*）")


class WordsBuildError(Exception):
    """Raised when an entry cannot be joined to Anki or CEDICT (exit 2)."""


def split_entry(entry: str) -> Tuple[str, Optional[int], str, str]:
    """``点1`` → (base ``点``, sense 1, full ``点``, short ``点``); ``没（有）`` → (``没（有）``, None, ``没有``, ``没``)."""
    m = ENTRY_RE.match(entry)
    base, sense = m.group(1), m.group(2)
    full = base.replace("（", "").replace("）", "")
    short = BRACKET_GROUP_RE.sub("", base)
    return base, (int(sense) if sense else None), full, short


def parse_pos_zh(pos_zh: str) -> List[str]:
    """``动、（名、量）`` → ``['v', 'n', 'mw']``; empty → ``[]``. Unknown tags are dropped."""
    out: List[str] = []
    s = (pos_zh or "").replace("（", "").replace("）", "")
    for part in s.split("、"):
        part = part.strip()
        for p in POS_ZH_MAP.get(part, []):
            if p not in out:
                out.append(p)
    return out


def audio_key_for(word: str, pinyin: str) -> str:
    """§2.6: word entries 地/得 whose primary pinyin is ``de`` use the sense key."""
    if word in SENSE_AUDIO_OVERRIDES and pinyin_plain(pinyin) == "de":
        return SENSE_AUDIO_OVERRIDES[word]
    return word


def _cedict_row(word: str, cedict: Optional[Cedict]) -> Optional[Dict[str, Any]]:
    if not cedict:
        return None
    e = cedict.by_simp.get(word)
    if not e:
        return None
    defs = cedict_definitions(e)
    return {
        "simplified": word,
        "traditional": e.get("traditional") or word,
        "pinyin": defs[0]["pinyin"] if defs else "",
        "pos_zh": "",
        "meanings_en": [d["definition_en"] for d in defs],
    }


def build_word_entries(
    data_dir: Path,
    anki: Optional[Dict] = None,
    cedict: Optional[Cedict] = None,
) -> List[Dict[str, Any]]:
    """Build unlocalized word entries in SSOT band/line order with ids 1..N."""
    raw = load_ssot_words(data_dir)
    numbered = load_numbered_senses(data_dir)
    anki = anki if anki is not None else load_anki(data_dir)
    anki_keys = {k for band in anki.values() for k in band}
    out: List[Dict[str, Any]] = []
    for idx, e in enumerate(raw, start=1):
        entry = e["entry"]
        _, sense, full, short = split_entry(entry)
        word = full if full in anki_keys else short
        alt_forms = [x for x in dict.fromkeys((full, short)) if x != word]
        rows: List[Tuple[str, Dict[str, Any]]] = []
        for band in e["levels"]:
            idx_b = anki.get(band, {})
            r = idx_b.get(word)
            if not r:
                r = next((idx_b[a] for a in alt_forms if a in idx_b), None)
            if r:
                rows.append((band, r[0]))
        if not rows:
            c = _cedict_row(word, cedict)
            if not c:
                raise WordsBuildError(f"word entry {entry!r} ({word}) has no Anki row and no CEDICT fallback")
            rows = [(e["levels"][0], c)]
        rows.sort(key=lambda br: BAND_LEVEL[br[0]])
        first = rows[0][1]
        pinyin, pos_zh = numbered.get(entry, (first["pinyin"], first.get("pos_zh", "")))
        pinyin_alt: List[str] = []
        for _, r in rows[1:]:
            if r["pinyin"] and r["pinyin"] != pinyin and r["pinyin"] not in pinyin_alt:
                pinyin_alt.append(r["pinyin"])
        trad = first.get("traditional") or word
        if len(trad) != len(word):
            trad = word if not cedict or word not in cedict.by_simp else (cedict.by_simp[word].get("traditional") or word)
            if len(trad) != len(word):
                trad = word
        n_syl = len(word)
        syl = segment_pinyin(pinyin.split("/")[0], n_syl)
        pinyin_numeric = " ".join(syl) if syl else pinyin_plain(pinyin)
        meanings_en: List[str] = []
        for _, r in rows:
            for m in r.get("meanings_en", []):
                if m not in meanings_en:
                    meanings_en.append(m)
        band = e["hsk_band"]
        out.append({
            "id": idx,
            "entry": entry,
            "word": word,
            "sense": sense,
            "alt_forms": alt_forms,
            "trad_word": trad,
            "pinyin": pinyin,
            "pinyin_numeric": pinyin_numeric,
            "pinyin_alt": pinyin_alt,
            "hsk_level": BAND_LEVEL[band],
            "hsk_band": band,
            "levels": list(e["levels"]),
            "pos": parse_pos_zh(pos_zh),
            "pos_zh": pos_zh,
            "meanings_en": meanings_en,
            "chars": list(word),
            "audio_key": audio_key_for(word, pinyin),
        })
    return out
