#!/usr/bin/env python3
"""Write ``pwa/data/catalog.json`` and the two search indexes (§2.3/§2.4).

    python3 scripts/build_catalog.py --pwa-dir pwa [--generated-at 2026-01-01T00:00:00Z]

This is the only writer of ``catalog.json``, ``data/search_hanzi.json`` and
``words/search_words.json``. Only chunk files that exist are listed (partial state).
``generated_at`` honours ``SOURCE_DATE_EPOCH``.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.io import read_json, sha12, write_json_atomic  # noqa: E402
from lib.pinyin import pinyin_plain  # noqa: E402

HANZI_FIELDS = ["id", "char", "category", "chunk", "pinyin", "py", "ko", "hun", "alt"]
WORD_FIELDS = ["id", "entry", "word", "trad", "pinyin", "py", "ko", "band", "chunk"]
SEARCH_HANZI = "data/search_hanzi.json"
SEARCH_WORDS = "words/search_words.json"
AUDIO_INDEX = "audio/index.json"


def resolve_generated_at(explicit: Optional[str]) -> str:
    if explicit:
        return explicit
    sde = os.environ.get("SOURCE_DATE_EPOCH")
    dt = datetime.fromtimestamp(int(sde), timezone.utc) if sde else datetime.now(timezone.utc)
    return dt.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dedupe(xs):
    return list(dict.fromkeys(x for x in xs if x))


def hanzi_row(c: Dict[str, Any], chunk_idx: int) -> List[Any]:
    readings = c["readings"]
    pinyin = " / ".join(r["pinyin"] for r in readings)
    py = " ".join(_dedupe(pinyin_plain(r["pinyin"]) for r in readings))
    ko = "; ".join(_dedupe(m for r in readings for m in r["modern_meanings_ko"])[:4])
    if c["category"] == "traditional_only":
        hun = c.get("hun_eum_ko") or ""
        alt = "".join(c.get("simplified_ref") or [])
    else:
        hun = " / ".join(_dedupe(t["hun_eum_ko"] for t in c["traditional_variants"]))
        alt = "".join(t["trad"] for t in c["traditional_variants"] if t["trad"] != c["char"])
    return [c["id"], c["char"], c["category"], chunk_idx, pinyin, py, ko, hun, alt]


def word_row(w: Dict[str, Any], chunk_idx: int) -> List[Any]:
    ko = "; ".join(_dedupe(w["meanings_ko"])[:4])
    py = " ".join(_dedupe([pinyin_plain(w["pinyin"])] + [pinyin_plain(p) for p in w["pinyin_alt"]]))
    return [w["id"], w["entry"], w["word"], w["trad_word"], w["pinyin"], py, ko, w["hsk_band"], chunk_idx]


def _file_ref(pwa: Path, rel: str, count: int) -> Dict[str, Any]:
    p = pwa / rel
    return {"file": rel, "count": count, "bytes": p.stat().st_size, "sha256": sha12(p)}


def build_catalog(pwa: Path, generated_at: Optional[str] = None) -> Dict[str, Any]:
    chunks: List[Dict[str, Any]] = []
    hanzi_rows: List[List[Any]] = []
    for plan in K.CHUNK_PLAN:
        p = pwa / plan["file"]
        if not p.exists():
            continue
        data = read_json(p)
        recs = data["characters"]
        idx = len(chunks)
        chunks.append({
            "key": plan["key"], "file": plan["file"], "category": plan["category"],
            "hsk_level": plan["hsk_level"], "hsk_band": plan["hsk_band"], "part": plan["part"],
            "parts": plan["parts"], "label_ko": plan["label_ko"], "count": len(recs),
            "handwritten": sum(1 for r in recs if r.get("is_handwritten")),
            "id_first": recs[0]["id"], "id_last": recs[-1]["id"],
            "bytes": p.stat().st_size, "sha256": sha12(p), "chars": "".join(r["char"] for r in recs),
        })
        hanzi_rows += [hanzi_row(r, idx) for r in recs]

    word_chunks: List[Dict[str, Any]] = []
    word_rows: List[List[Any]] = []
    seen = set()
    for plan in K.word_chunk_plan(False) + K.word_chunk_plan(True):
        if plan["key"] in seen:
            continue
        p = pwa / plan["file"]
        if not p.exists():
            continue
        seen.add(plan["key"])
        recs = read_json(p)["words"]
        idx = len(word_chunks)
        word_chunks.append({
            "key": plan["key"], "file": plan["file"], "hsk_level": plan["hsk_level"], "hsk_band": plan["hsk_band"],
            "part": plan["part"], "parts": plan["parts"],
            "label_ko": plan["label_ko"],
            "count": len(recs), "id_first": recs[0]["id"], "id_last": recs[-1]["id"],
            "bytes": p.stat().st_size, "sha256": sha12(p),
        })
        word_rows += [word_row(w, idx) for w in recs]
    # Keep word chunks in band order (7-9 parts after 1..6).
    order = {b: i for i, b in enumerate(K.BANDS)}
    if [c["key"] for c in word_chunks] != [c["key"] for c in sorted(word_chunks, key=lambda c: (order[c["hsk_band"]], c["part"] or 0))]:
        raise SystemExit("ERROR: unexpected word chunk ordering")

    search: Dict[str, Any] = {}
    if hanzi_rows:
        write_json_atomic(pwa / SEARCH_HANZI, {"schema_version": K.SCHEMA_VERSION, "fields": HANZI_FIELDS, "rows": hanzi_rows})
        search["hanzi"] = _file_ref(pwa, SEARCH_HANZI, len(hanzi_rows))
    if word_rows:
        write_json_atomic(pwa / SEARCH_WORDS, {"schema_version": K.SCHEMA_VERSION, "fields": WORD_FIELDS, "rows": word_rows})
        search["words"] = _file_ref(pwa, SEARCH_WORDS, len(word_rows))

    audio = None
    audio_count = 0
    ap = pwa / AUDIO_INDEX
    if ap.exists():
        a = read_json(ap)
        if isinstance(a, dict) and "items" in a:
            audio_count = int(a.get("count", len(a["items"])))
            audio = _file_ref(pwa, AUDIO_INDEX, audio_count)

    cat_counts = {c: sum(ch["count"] for ch in chunks if ch["category"] == c) for c in K.CATEGORIES}
    return {
        "schema_version": K.SCHEMA_VERSION,
        "generated_at": resolve_generated_at(generated_at),
        "hsk_standard": K.HSK_STANDARD,
        "sources": {"hsk30_commit": K.HSK30_COMMIT, "unihan_version": K.UNIHAN_VERSION},
        "totals": {"hanzi": sum(cat_counts.values()), "hsk": cat_counts["hsk"], "ext_simp": cat_counts["ext_simp"],
                   "traditional_only": cat_counts["traditional_only"], "words": len(word_rows),
                   "audio_files": audio_count},
        "categories": [{"id": c, "label_ko": K.CATEGORY_LABEL_KO[c], "count": cat_counts[c]} for c in K.CATEGORIES],
        "chunks": chunks,
        "word_chunks": word_chunks,
        "search": search,
        "audio": audio,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pwa-dir", type=Path, default=Path("pwa"))
    ap.add_argument("--generated-at", default=None)
    args = ap.parse_args(argv)
    cat = build_catalog(args.pwa_dir, args.generated_at)
    n = write_json_atomic(args.pwa_dir / "data" / "catalog.json", cat)
    t = cat["totals"]
    print(f"catalog.json: {len(cat['chunks'])} hanzi chunks, {len(cat['word_chunks'])} word chunks, "
          f"{n:,} bytes")
    print(f"  totals: hanzi={t['hanzi']} (hsk={t['hsk']} ext_simp={t['ext_simp']} trad_only={t['traditional_only']}) "
          f"words={t['words']} audio_files={t['audio_files']}")
    for k, v in cat["search"].items():
        print(f"  search {k}: {v['file']} rows={v['count']} bytes={v['bytes']:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
