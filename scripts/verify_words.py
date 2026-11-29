#!/usr/bin/env python3
"""Verify word chunks (§3.10). Exit 0 on 0 errors; 0 word chunks in the catalog passes.

    python3 scripts/verify_words.py [--catalog pwa/data/catalog.json | WORDS_MASTER.json]
                                    [--data-dir raw_data] [--expect-complete]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.io import read_json, sha12  # noqa: E402
from lib.ko_rules import gloss_errors, note_errors  # noqa: E402
from lib.pinyin import pinyin_plain  # noqa: E402
from lib.schema_check import def_errors, schema_errors  # noqa: E402
from lib.words import audio_key_for  # noqa: E402


def check_word(w: Dict[str, Any], errs: List[str]) -> None:
    e = w["entry"]
    if "TODO" in json.dumps(w, ensure_ascii=False):
        errs.append(f"TODO({e}): record contains TODO")
    mm = w["meanings_ko"]
    if not (1 <= len(mm) <= 8):
        errs.append(f"KO({e}): meanings_ko must have 1..8 items")
    for m in mm:
        errs += [f"KO({e}): {x}" for x in gloss_errors(m)]
    errs += [f"KO({e}): {x}" for x in note_errors(w.get("usage_note_ko"))]
    if w["chars"] != list(w["word"]):
        errs.append(f"CHARS({e}): chars != list(word)")
    if w["audio_key"] != audio_key_for(w["word"], w["pinyin"]):
        errs.append(f"AUDIO({e}): audio_key {w['audio_key']} violates the §2.6 rule")
    bad_pos = [p for p in w["pos"] if p not in K.POS_ENUM]
    if bad_pos:
        errs.append(f"POS({e}): {bad_pos} outside enum")
    if len(w["trad_word"]) != len(w["word"]):
        errs.append(f"TRAD({e}): trad_word length != word length")
    if not w["pinyin"].strip():
        errs.append(f"PINYIN({e}): empty pinyin")
    if w["hsk_band"] != w["levels"][0] or K.BAND_LEVEL[w["hsk_band"]] != w["hsk_level"]:
        errs.append(f"BAND({e}): hsk_band/hsk_level must be the band of min(levels)")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", type=Path, default=None)
    ap.add_argument("--catalog", type=Path, default=None)
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--expect-complete", action="store_true")
    args = ap.parse_args(argv)
    target = args.catalog or args.target or Path("pwa/data/catalog.json")
    errs: List[str] = []
    warns: List[str] = []
    if not target.exists():
        print(f"VALIDATION FAILED: {target} not found")
        return 1
    data = read_json(target)
    words: List[Dict[str, Any]] = []
    catalog_chars: Optional[set] = None
    catalog_complete = False
    if "chunks" in data:
        pwa = target.parent.parent
        catalog = data
        for e in schema_errors("catalog", catalog):
            errs.append(e)
        catalog_chars = set("".join(c["chars"] for c in catalog["chunks"]))
        catalog_complete = len(catalog_chars) == K.TOTAL_HANZI
        for idx, entry in enumerate(catalog["word_chunks"]):
            p = pwa / entry["file"]
            if not p.exists():
                errs.append(f"CATALOG: word chunk missing {entry['file']}")
                continue
            d = read_json(p)
            errs += [f"{entry['file']}: {x}" for x in schema_errors("words_chunk", d)]
            recs = d["words"]
            size = p.stat().st_size
            if size > K.CHUNK_MAX_BYTES:
                errs.append(f"SIZE: {entry['file']} is {size:,} bytes")
            for k, (a, b) in {
                "count": (entry["count"], len(recs)), "meta.total": (d["meta"]["total_words"], len(recs)),
                "id_first": (entry["id_first"], recs[0]["id"]), "id_last": (entry["id_last"], recs[-1]["id"]),
                "bytes": (entry["bytes"], size), "sha256": (entry["sha256"], sha12(p)),
                "meta.chunk_key": (d["meta"]["chunk_key"], entry["key"]),
            }.items():
                if a != b:
                    errs.append(f"CATALOG({entry['key']}): {k} mismatch ({a} != {b})")
            for w in recs:
                if w["hsk_band"] != entry["hsk_band"]:
                    errs.append(f"BAND({w['entry']}): band {w['hsk_band']} in {entry['key']} file")
                w["_chunk"] = idx
            words += recs
        sw = catalog.get("search", {}).get("words")
        if catalog["word_chunks"]:
            if not sw:
                errs.append("SEARCH: catalog has word chunks but no search.words")
            else:
                sp = pwa / sw["file"]
                s = read_json(sp)
                errs += schema_errors("search_index", s)
                if sw["sha256"] != sha12(sp) or sw["bytes"] != sp.stat().st_size or sw["count"] != len(s["rows"]):
                    errs.append("SEARCH: catalog search.words entry mismatch")
                by_id = {w["id"]: w for w in words}
                if len(s["rows"]) != len(words):
                    errs.append(f"SEARCH: {len(s['rows'])} rows != {len(words)} words")
                for row in s["rows"]:
                    w = by_id.get(row[0])
                    if not w or row[1] != w["entry"] or row[2] != w["word"] or row[3] != w["trad_word"] \
                            or row[4] != w["pinyin"] or row[7] != w["hsk_band"] or row[8] != w["_chunk"] \
                            or pinyin_plain(w["pinyin"]) not in row[5].split(" "):
                        errs.append(f"SEARCH: row {row[:3]} inconsistent with chunks")
                        break
        mode = f"catalog {target} ({len(catalog['word_chunks'])} word chunks)"
    else:
        words = data["words"]
        for w in words:
            errs += [f"{w['entry']}: {x}" for x in def_errors("words_chunk", "WordRecord", w, limit=3)]
        mode = f"master {target}"

    for w in words:
        w.pop("_chunk", None)
    ent = Counter(w["entry"] for w in words)
    errs += [f"DUP: entry {e} x{n}" for e, n in ent.items() if n > 1]
    pairs = Counter((w["word"], w["sense"]) for w in words)
    errs += [f"DUP: (word, sense) {p} x{n}" for p, n in pairs.items() if n > 1]
    ids = sorted(w["id"] for w in words)
    for band in K.BANDS:
        bids = sorted(w["id"] for w in words if w["hsk_band"] == band)
        if bids and bids != list(range(bids[0], bids[0] + len(bids))):
            errs.append(f"IDS: word ids in band {band} are not contiguous")
    for w in words:
        check_word(w, errs)
        if catalog_chars is not None:
            missing = [c for c in w["chars"] if c not in catalog_chars]
            if missing:
                (errs if (catalog_complete or args.expect_complete) else warns).append(
                    f"CHARS({w['entry']}): {''.join(missing)} not in catalog")
    if args.expect_complete:
        if len(words) != K.TOTAL_WORDS:
            errs.append(f"TOTALS: {len(words)} words != {K.TOTAL_WORDS}")
        bc = Counter(w["hsk_band"] for w in words)
        if {b: bc.get(b, 0) for b in K.BANDS} != K.WORD_BAND_COUNTS:
            errs.append(f"TOTALS: band counts {dict(bc)} != {K.WORD_BAND_COUNTS}")
        if ids != list(range(1, K.TOTAL_WORDS + 1)):
            errs.append(f"IDS: ids are not exactly 1..{K.TOTAL_WORDS}")
    if args.data_dir and words:
        from lib.sources import load_ssot_words

        ssot = {i + 1: e for i, e in enumerate(load_ssot_words(args.data_dir))}
        for w in words:
            s = ssot.get(w["id"])
            if not s or s["entry"] != w["entry"] or s["levels"] != w["levels"] or s["hsk_band"] != w["hsk_band"]:
                errs.append(f"SSOT({w['entry']}): entry/levels differ from SSOT")
        bc = Counter(w["hsk_band"] for w in words)
        for b, n in bc.items():
            if n != K.WORD_BAND_COUNTS[b]:
                errs.append(f"SSOT: band {b} has {n} words != {K.WORD_BAND_COUNTS[b]}")

    print(f"verify_words: {mode}: {len(words)} words")
    for w in warns[:20]:
        print(f"  WARN {w}")
    if len(warns) > 20:
        print(f"  ... {len(warns) - 20} more warnings")
    if errs:
        print(f"VALIDATION FAILED ({len(errs)} errors):")
        for e in errs[:100]:
            print(" -", e)
        return 1
    print(f"VALIDATION PASSED: 0 errors, {len(warns)} warnings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
