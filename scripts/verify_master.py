#!/usr/bin/env python3
"""Verify hanzi data (§3.10). Exit 0 on 0 errors; warnings are printed.

    python3 scripts/verify_master.py [--catalog pwa/data/catalog.json | MASTER.json]
                                     [--data-dir raw_data] [--expect-complete]

With a catalog, every listed chunk is loaded and checked against its catalog entry.
With a master JSON (``dist/master_all.json``), the records are checked directly.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.geometry import is_safe_path_d  # noqa: E402
from lib.io import read_json, sha12  # noqa: E402
from lib.ko_rules import gloss_errors, hun_errors, hun_warning, note_errors  # noqa: E402
from lib.loc_validate import validate_example  # noqa: E402
from lib.pinyin import marks_to_numeric  # noqa: E402
from lib.schema_check import def_errors, schema_errors  # noqa: E402
from lib.unihan import is_big5, traditional_variants_for  # noqa: E402


class Report:
    def __init__(self) -> None:
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def check_record(c: Dict[str, Any], rep: Report, trad_only_chars: Optional[set] = None) -> None:
    ch = c["char"]
    cat = c["category"]
    g = c["geometry"]
    n_s, n_m, n_v = len(g["strokes"]), len(g["medians"]), len(g["stroke_vectors"])
    if not (n_s == n_m == n_v == c["stroke_count"]) or n_s == 0:
        rep.err(f"GEOM({ch}): strokes={n_s} medians={n_m} vectors={n_v} stroke_count={c['stroke_count']}")
    for si, med in enumerate(g["medians"]):
        if len(med) < 2:
            rep.err(f"MEDIAN({ch}#{si + 1}): needs >= 2 points")
        for x, y in med:
            if not (K.GEOM_MIN <= x <= K.GEOM_MAX and K.GEOM_MIN <= y <= K.GEOM_MAX):
                rep.err(f"BOUNDS({ch}#{si + 1}): point ({x}, {y}) out of range")
                break
    for si, d in enumerate(g["strokes"]):
        if not is_safe_path_d(d):
            rep.err(f"PATH({ch}#{si + 1}): path d fails PATH_D_RE / length")
    if c["qa_flags"].get("svg_missing"):
        rep.err(f"SVG({ch}): svg_missing is true")
    if c["is_polyphone"] != (len(c["readings"]) > 1):
        rep.err(f"POLY({ch}): is_polyphone={c['is_polyphone']} != {len(c['readings']) > 1}")

    tvs = c["traditional_variants"]
    if cat == "traditional_only":
        expected_1n = len(c.get("sibling_traditionals") or []) > 0
        if tvs:
            rep.err(f"TRAD({ch}): traditional_only must have traditional_variants == []")
        for k in ("simplified_ref", "simplified_ref_resolved", "unihan_simplified_variant", "unihan_khangul",
                  "hun_eum_ko", "distinction_note_ko", "sibling_traditionals"):
            if k not in c:
                rep.err(f"TRAD({ch}): missing {k}")
        if ch in (c.get("simplified_ref") or []):
            rep.err(f"TRAD({ch}): char is in its own simplified_ref")
        if not c.get("simplified_ref"):
            rep.err(f"TRAD({ch}): simplified_ref is empty")
        if c.get("distinction_note_ko") is None:
            rep.err(f"TRAD({ch}): distinction_note_ko must be non-null")
        for e in hun_errors(c.get("hun_eum_ko")):
            rep.err(f"KO({ch}): {e}")
        for e in note_errors(c.get("distinction_note_ko")):
            rep.err(f"KO({ch}): {e}")
        w = hun_warning(c.get("hun_eum_ko"), c.get("unihan_khangul"))
        if w:
            rep.warn(f"HUN({ch}): {w}")
        if c["hsk_level"] is not None or c["hsk_band"] is not None or c["is_handwritten"]:
            rep.err(f"CAT({ch}): traditional_only must have null hsk_level/hsk_band and is_handwritten=false")
    else:
        expected_1n = len(tvs) > 1
        trads = [t["trad"] for t in tvs]
        if ch in trads and len(trads) > 1 and not is_big5(ch):
            rep.err(f"SELF_VARIANT({ch}): self entry kept although {ch} is not in Big5")
        if not tvs:
            rep.err(f"TRAD({ch}): hsk/ext_simp needs >= 1 traditional variant")
        for t in tvs:
            if t["is_same_as_simplified"] != (t["trad"] == ch):
                rep.err(f"TRAD({ch}->{t['trad']}): is_same_as_simplified wrong")
            for e in hun_errors(t["hun_eum_ko"]):
                rep.err(f"KO({ch}->{t['trad']}): {e}")
            for e in note_errors(t.get("distinction_note_ko")):
                rep.err(f"KO({ch}->{t['trad']}): {e}")
            w = hun_warning(t["hun_eum_ko"], t.get("unihan_khangul"))
            if w:
                rep.warn(f"HUN({ch}->{t['trad']}): {w}")
        if cat == "hsk":
            if c["hsk_level"] is None or c["hsk_band"] != K.LEVEL_BAND.get(c["hsk_level"]):
                rep.err(f"CAT({ch}): hsk record with inconsistent hsk_level/hsk_band")
        elif c["hsk_level"] is not None or c["hsk_band"] is not None or c["is_handwritten"]:
            rep.err(f"CAT({ch}): ext_simp must have null hsk_level/hsk_band and is_handwritten=false")
    if c["qa_flags"]["has_1_to_n_traditional"] != expected_1n:
        rep.err(f"1TO_N({ch}): has_1_to_n_traditional={c['qa_flags']['has_1_to_n_traditional']} != {expected_1n}")

    if "TODO" in json.dumps(c, ensure_ascii=False):
        rep.err(f"TODO({ch}): record contains TODO")
    for r in c["readings"]:
        for m in r["modern_meanings_ko"]:
            for e in gloss_errors(m):
                rep.err(f"KO({ch}): {e}")
        for e in note_errors(r.get("usage_note_ko")):
            rep.err(f"KO({ch}): {e}")
        if r["pinyin"] and marks_to_numeric(r["pinyin"]) != r["pinyin_numeric"]:
            rep.warn(f"PINYIN({ch}): {r['pinyin']} vs numeric {r['pinyin_numeric']}")
    for i, ex in enumerate(c["examples"]):
        for e in validate_example(ex, ch, cat, f"EX({ch}#{i + 1})", trad_only_chars):
            rep.err(e)


def load_from_catalog(cat_path: Path, rep: Report) -> Tuple[List[Tuple[Dict, Dict, List[Dict]]], Dict]:
    pwa = cat_path.parent.parent
    catalog = read_json(cat_path)
    for e in schema_errors("catalog", catalog):
        rep.err(e)
    out = []
    for entry in catalog["chunks"]:
        p = pwa / entry["file"]
        if not p.exists():
            rep.err(f"CATALOG: chunk file missing {entry['file']}")
            continue
        data = read_json(p)
        for e in schema_errors("hanzi_chunk", data):
            rep.err(f"{entry['file']}: {e}")
        recs = data["characters"]
        meta = data["meta"]
        size = p.stat().st_size
        if size > K.CHUNK_MAX_BYTES:
            rep.err(f"SIZE: {entry['file']} is {size:,} bytes > {K.CHUNK_MAX_BYTES:,}")
        checks = {
            "count": (entry["count"], len(recs)), "meta.total": (meta["total_characters"], len(recs)),
            "id_first": (entry["id_first"], recs[0]["id"]), "id_last": (entry["id_last"], recs[-1]["id"]),
            "meta.id_first": (meta["id_first"], recs[0]["id"]), "meta.id_last": (meta["id_last"], recs[-1]["id"]),
            "bytes": (entry["bytes"], size), "sha256": (entry["sha256"], sha12(p)),
            "chars": (entry["chars"], "".join(r["char"] for r in recs)),
            "meta.chunk_key": (meta["chunk_key"], entry["key"]), "meta.category": (meta["category"], entry["category"]),
            "handwritten": (entry["handwritten"], sum(1 for r in recs if r["is_handwritten"])),
        }
        for k, (a, b) in checks.items():
            if a != b:
                rep.err(f"CATALOG({entry['key']}): {k} mismatch ({str(a)[:40]} != {str(b)[:40]})")
        plan = next((pl for pl in K.CHUNK_PLAN if pl["key"] == entry["key"]), None)
        if plan is None:
            rep.err(f"CATALOG: unknown chunk key {entry['key']}")
        else:
            for k in ("file", "category", "hsk_level", "hsk_band", "part", "parts", "label_ko", "id_first", "id_last", "count"):
                if plan[k] != entry[k]:
                    rep.err(f"CATALOG({entry['key']}): {k}={entry[k]!r} != plan {plan[k]!r}")
        for r in recs:
            if r["category"] != entry["category"]:
                rep.err(f"CAT({r['char']}): category {r['category']} in {entry['category']} chunk")
        out.append((entry, meta, recs))
    return out, catalog


def verify_against_sources(records: List[Dict[str, Any]], data_dir: Path, rep: Report, complete: bool) -> None:
    from lib.sources import load_mmah, load_ssot_hanzi, unihan_dir
    from lib.unihan import is_traditional_only, load_unihan

    ssot = load_ssot_hanzi(data_dir)
    graphics, _ = load_mmah(data_dir)
    u = load_unihan(unihan_dir(data_dir))
    hset = {s["char"] for s in ssot}
    fresh = {}
    for c in graphics:
        fresh[c] = "hsk" if c in hset else ("traditional_only" if is_traditional_only(c, u.ksimp) else "ext_simp")
    by_char = {r["char"]: r for r in records}
    # HSK order per band
    for band in K.BANDS:
        ss = [s for s in ssot if s["hsk_band"] == band]
        have = [r for r in sorted(records, key=lambda r: r["id"]) if r["category"] == "hsk" and r["hsk_band"] == band]
        if not have:
            continue
        if [r["char"] for r in have] != [s["char"] for s in ss]:
            rep.err(f"SSOT: HSK band {band} character set/order differs from SSOT ({len(have)} vs {len(ss)})")
        hw = sum(1 for r in have if r["is_handwritten"])
        if hw != K.HANDWRITTEN_COUNTS[band]:
            rep.err(f"SSOT: band {band} handwritten {hw} != {K.HANDWRITTEN_COUNTS[band]}")
        for r, s in zip(have, ss):
            if r["char"] == s["char"] and r["is_handwritten"] != s["is_handwritten"]:
                rep.err(f"SSOT({r['char']}): is_handwritten mismatch")
    for ch, r in by_char.items():
        if ch not in fresh:
            rep.err(f"PARTITION({ch}): not in Make Me a Hanzi")
        elif fresh[ch] != r["category"]:
            rep.err(f"PARTITION({ch}): category {r['category']} != fresh classification {fresh[ch]}")
        if r["category"] != "traditional_only":
            exp = traditional_variants_for(ch, u.ktrad)
            got = [t["trad"] for t in r["traditional_variants"]]
            if got != exp:
                rep.err(f"TRADLIST({ch}): {got} != traditional_variants_for {exp}")
            for t in r["traditional_variants"]:
                if t["unihan_khangul"] != list(u.khangul.get(t["trad"], [])):
                    rep.err(f"KHANGUL({ch}->{t['trad']}): {t['unihan_khangul']} != kHangul(trad)")
    if complete and len(by_char) != len(graphics):
        rep.err(f"PARTITION: {len(by_char)} records != {len(graphics)} MMAH characters")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", type=Path, default=None, help="catalog.json or a master JSON")
    ap.add_argument("--catalog", type=Path, default=None)
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--expect-complete", action="store_true")
    args = ap.parse_args(argv)
    target = args.catalog or args.target or Path("pwa/data/catalog.json")

    rep = Report()
    if not target.exists():
        print(f"VALIDATION FAILED: {target} not found")
        return 1
    data = read_json(target)
    if "chunks" in data:
        chunks, catalog = load_from_catalog(target, rep)
        records = [r for _, _, recs in chunks for r in recs]
        mode = f"catalog {target} ({len(chunks)} chunks)"
    else:
        catalog = None
        records = data["characters"]
        mode = f"master {target}"

    trad_only_chars = {r["char"] for r in records if r["category"] == "traditional_only"}
    counts = Counter(r["char"] for r in records)
    for ch, n in counts.items():
        if n > 1:
            rep.err(f"DUP: character {ch} appears {n} times")
    ids = [r["id"] for r in records]
    if len(set(ids)) != len(ids):
        rep.err(f"IDS: {len(ids) - len(set(ids))} duplicate ids")
    if ids != sorted(ids):
        rep.err("IDS: ids are not increasing in catalog order")
    if args.expect_complete and ids != list(range(1, K.TOTAL_HANZI + 1)):
        rep.err(f"IDS: ids are not exactly 1..{K.TOTAL_HANZI} in catalog order")
    if catalog is None:
        for r in records:
            for e in def_errors("hanzi_chunk", "CharacterRecord", r, limit=3):
                rep.err(f"{r['char']}: {e}")
    for r in records:
        check_record(r, rep, trad_only_chars)

    if args.data_dir:
        verify_against_sources(records, args.data_dir, rep, args.expect_complete)
    if args.expect_complete:
        cc = Counter(r["category"] for r in records)
        for cat, n in K.CATEGORY_COUNTS.items():
            if cc.get(cat, 0) != n:
                rep.err(f"TOTALS: {cat} {cc.get(cat, 0)} != {n}")
        if catalog is not None:
            t = catalog["totals"]
            exp = {"hanzi": K.TOTAL_HANZI, "hsk": K.TOTAL_HSK, "ext_simp": K.TOTAL_EXT_SIMP,
                   "traditional_only": K.TOTAL_TRAD_ONLY}
            for k, v in exp.items():
                if t.get(k) != v:
                    rep.err(f"TOTALS: catalog.totals.{k}={t.get(k)} != {v}")

    unresolved = sum(1 for r in records if r["category"] == "traditional_only" and not r.get("simplified_ref_resolved"))
    if unresolved:
        rep.warn(f"simplified_ref_resolved=false for {unresolved} traditional_only records")
    one_n = Counter(r["category"] for r in records if r["qa_flags"]["has_1_to_n_traditional"])
    print(f"verify_master: {mode}: {len(records)} records "
          f"(hsk={sum(1 for r in records if r['category'] == 'hsk')}, "
          f"ext_simp={sum(1 for r in records if r['category'] == 'ext_simp')}, "
          f"traditional_only={len(trad_only_chars)}); 1:N {dict(one_n)}")
    for w in rep.warnings[:40]:
        print(f"  WARN {w}")
    if len(rep.warnings) > 40:
        print(f"  ... {len(rep.warnings) - 40} more warnings")
    if rep.errors:
        print(f"VALIDATION FAILED ({len(rep.errors)} errors):")
        for e in rep.errors[:100]:
            print(" -", e)
        return 1
    print(f"VALIDATION PASSED: 0 errors, {len(rep.warnings)} warnings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
