#!/usr/bin/env python3
"""HSK 3.0 (2025) official vocabulary — 10,940 entries (§3.5).

    build           --data-dir raw_data --out dist/words_master.json [--ko-loc dist/words_ko_loc.json]
    export-batches  --master dist/words_master.json --out-dir batches/words [--batch-size 100]
                    [--hanzi-master dist/master_all.json] [--force]
    split           --master dist/words_master.json --pwa-dir pwa [--require-complete]
                    [--max-chunk-bytes 3145728]

The merged words localization is written to ``dist/words_ko_loc.json`` (outside the
``dist/ko_loc_*.json`` hanzi glob).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.io import dumps, read_json, write_json_atomic  # noqa: E402
from lib.sources import load_cedict  # noqa: E402
from lib.words import WordsBuildError, build_word_entries  # noqa: E402

WORD_FIELDS = ("id", "entry", "word", "sense", "alt_forms", "trad_word", "pinyin", "pinyin_numeric", "pinyin_alt",
               "hsk_level", "hsk_band", "levels", "pos", "pos_zh", "meanings_ko", "usage_note_ko", "chars", "audio_key")


def build_master(data_dir: Path, ko_loc: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ko_loc = ko_loc or {}
    cedict = load_cedict(data_dir)
    entries = build_word_entries(data_dir, cedict=cedict)
    words: List[Dict[str, Any]] = []
    hints: Dict[str, Any] = {}
    for e in entries:
        loc = ko_loc.get(e["entry"])
        if loc:
            meanings = list(loc["meanings_ko"])
            note = loc.get("usage_note_ko")
        else:
            meanings = ["TODO: " + "; ".join(e["meanings_en"][:2])]
            note = None
        rec = dict(e, meanings_ko=meanings, usage_note_ko=note)
        words.append({k: rec[k] for k in WORD_FIELDS})
        ce = cedict.by_simp.get(e["word"]) or {}
        hints[e["entry"]] = {
            "meanings_en": e["meanings_en"],
            "cedict_en": [d.strip() for d in (ce.get("definitions") or {}).values()],
        }
    bands = Counter(w["hsk_band"] for w in words)
    return {
        "meta": {
            "schema_version": K.SCHEMA_VERSION, "source": K.WORDS_SOURCE,
            "total_words": len(words), "band_counts": {b: bands.get(b, 0) for b in K.BANDS},
            "headwords": len({w["word"] for w in words}),
            "localized": sum(1 for w in words if is_complete(w)),
        },
        "words": words,
        "hints": hints,
    }


def is_complete(w: Dict[str, Any]) -> bool:
    return "TODO" not in dumps(w) and bool(w["meanings_ko"])


def cmd_build(args) -> int:
    try:
        ko = {}
        for path in args.ko_loc:
            ko.update(read_json(path))
        master = build_master(args.data_dir, ko)
    except (WordsBuildError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    m = master["meta"]
    if m["total_words"] != K.TOTAL_WORDS or m["band_counts"] != K.WORD_BAND_COUNTS:
        print(f"ERROR: totals {m['total_words']} / bands {m['band_counts']} != expected "
              f"{K.TOTAL_WORDS} / {K.WORD_BAND_COUNTS}", file=sys.stderr)
        return 2
    pairs = Counter((w["word"], w["sense"]) for w in master["words"])
    dups = [p for p, n in pairs.items() if n > 1]
    if dups:
        print(f"ERROR: duplicate (word, sense) pairs: {dups[:10]}", file=sys.stderr)
        return 2
    write_json_atomic(args.out, master)
    print("=== Words build summary ===")
    print(f"  entries {m['total_words']}  headwords {m['headwords']}  localized {m['localized']}")
    print("  bands " + ", ".join(f"{b}: {n}" for b, n in m["band_counts"].items()))
    overrides = [w["entry"] for w in master["words"] if w["audio_key"] != w["word"]]
    print(f"  audio_key overrides: {overrides}")
    print(f"  output: {args.out} ({args.out.stat().st_size:,} bytes)")
    return 0


def cmd_export_batches(args) -> int:
    master = read_json(args.master)
    words = master["words"]
    hz_hint: Dict[str, List[str]] = {}
    if args.hanzi_master:
        for r in read_json(args.hanzi_master)["characters"]:
            ms = [m for rd in r["readings"] for m in rd["modern_meanings_ko"] if "TODO" not in m]
            if ms:
                hz_hint[r["char"]] = list(dict.fromkeys(ms))[:4]
    by_word: Dict[str, List[Dict[str, Any]]] = {}
    for w in words:
        by_word.setdefault(w["word"], []).append(w)
    items = []
    for w in words:
        h = master["hints"][w["entry"]]
        items.append({
            "entry": w["entry"], "word": w["word"], "sense": w["sense"], "alt_forms": w["alt_forms"],
            "trad_word": w["trad_word"], "pinyin": w["pinyin"], "pinyin_alt": w["pinyin_alt"],
            "hsk_band": w["hsk_band"], "levels": w["levels"], "pos": w["pos"], "pos_zh": w["pos_zh"],
            "meanings_en": h["meanings_en"], "cedict_en": h["cedict_en"],
            "sibling_senses": [{"entry": s["entry"], "pos_zh": s["pos_zh"], "meanings_en": master["hints"][s["entry"]]["meanings_en"]}
                               for s in by_word[w["word"]] if s["entry"] != w["entry"]],
            "hanzi_ko_hint": {c: hz_hint[c] for c in dict.fromkeys(w["chars"]) if c in hz_hint},
        })
    bs = args.batch_size
    total = (len(items) + bs - 1) // bs
    args.out_dir.mkdir(parents=True, exist_ok=True)
    conflicts = 0
    for n in range(total):
        payload = {"batch_set": "words", "batch_no": n + 1, "batch_total": total, "schema": "loc_words_v2",
                   "instructions_ref": "docs/LOCALIZATION_GUIDE.md", "items": items[n * bs:(n + 1) * bs]}
        p = args.out_dir / f"in_{n + 1:03d}.json"
        text = dumps(payload, minify=False) + "\n"
        if p.exists() and p.read_text(encoding="utf-8") != text and not args.force:
            print(f"ERROR: {p} exists and differs (use --force to overwrite)")
            conflicts += 1
            continue
        p.write_text(text, encoding="utf-8")
    if conflicts:
        return 1
    write_json_atomic(args.out_dir / "manifest.json", {
        "set": "words", "batch_size": bs, "batch_total": total, "item_count": len(items),
        "items_sha256": hashlib.sha256(dumps(items).encode("utf-8")).hexdigest()}, minify=False)
    print(f"Exported {total} batches ({len(items)} items) to {args.out_dir}")
    return 0


def chunk_payload(plan: Dict[str, Any], recs: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "meta": {"schema_version": K.SCHEMA_VERSION, "source": K.WORDS_SOURCE, "chunk_key": plan["key"],
                 "hsk_level": plan["hsk_level"], "hsk_band": plan["hsk_band"], "part": plan["part"],
                 "parts": plan["parts"], "total_words": len(recs), "id_first": recs[0]["id"], "id_last": recs[-1]["id"]},
        "words": recs,
    }


def cmd_split(args) -> int:
    master = read_json(args.master)
    by_band: Dict[str, List[Dict[str, Any]]] = {}
    for w in sorted(master["words"], key=lambda w: w["id"]):
        by_band.setdefault(w["hsk_band"], []).append(w)
    written, skipped, errors = [], [], 0
    for band in K.BANDS:
        recs = by_band.get(band, [])
        if not recs:
            skipped.append((band, "no records"))
            continue
        bad = [w["entry"] for w in recs if not is_complete(w)]
        if bad:
            skipped.append((band, f"{len(bad)} incomplete records"))
            continue
        plans = [p for p in K.word_chunk_plan(False) if p["hsk_band"] == band]
        payloads = [(plans[0], chunk_payload(plans[0], recs))]
        if band == "7-9" and len(recs) >= 2 and len(dumps(payloads[0][1]).encode("utf-8")) > args.max_chunk_bytes:
            plans = [p for p in K.word_chunk_plan(True) if p["hsk_band"] == band]
            half = (len(recs) + 1) // 2
            payloads = [(plans[0], chunk_payload(plans[0], recs[:half])), (plans[1], chunk_payload(plans[1], recs[half:]))]
        oversized = [plan["key"] for plan, payload in payloads
                     if len(dumps(payload).encode("utf-8")) > args.max_chunk_bytes]
        if oversized:
            print(f"ERROR: word chunks {oversized} exceed {args.max_chunk_bytes:,} bytes")
            errors += 1
            continue
        for plan, payload in payloads:
            n = write_json_atomic(args.pwa_dir / plan["file"], payload)
            written.append((plan["key"], plan["file"], n))
        if band == "7-9":
            for old in K.word_chunk_plan(len(payloads) == 1):
                if old["hsk_band"] == band:
                    (args.pwa_dir / old["file"]).unlink(missing_ok=True)
    for key, file, n in written:
        print(f"  wrote {key:12s} {file} ({n:,} bytes)")
    for band, why in skipped:
        print(f"  WARN skipped band {band}: {why}")
    print(f"Split: {len(written)} word chunks written, {len(skipped)} bands skipped, {errors} errors")
    if errors:
        return 1
    if args.require_complete and skipped:
        print("ERROR: --require-complete and some bands are incomplete")
        return 1
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--data-dir", type=Path, default=Path("raw_data"))
    b.add_argument("--out", type=Path, default=Path("dist/words_master.json"))
    b.add_argument("--ko-loc", type=Path, nargs="+", default=[], help="word translations, later files take precedence")
    e = sub.add_parser("export-batches")
    e.add_argument("--master", type=Path, default=Path("dist/words_master.json"))
    e.add_argument("--out-dir", type=Path, default=Path("batches/words"))
    e.add_argument("--batch-size", type=int, default=100)
    e.add_argument("--hanzi-master", type=Path, default=None)
    e.add_argument("--force", action="store_true")
    s = sub.add_parser("split")
    s.add_argument("--master", type=Path, default=Path("dist/words_master.json"))
    s.add_argument("--pwa-dir", type=Path, default=Path("pwa"))
    s.add_argument("--require-complete", action="store_true")
    s.add_argument("--max-chunk-bytes", type=int, default=K.CHUNK_MAX_BYTES)
    args = ap.parse_args(argv)
    return {"build": cmd_build, "export-batches": cmd_export_batches, "split": cmd_split}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
