#!/usr/bin/env python3
"""Validate and merge localization batches (§3.6).

    --set {level7_9,ext_simp,trad_only,words} [--batches-dir batches] --out dist/ko_loc_<set>.json
          [--strict] [--report dist/merge_report_<set>.json]
    --set X --status [--json]           # done / invalid / pending lists; always exit 0
    --set X --validate-only FILE        # agent self-check; exit 0 or 1

The words set should be written to ``dist/words_ko_loc.json`` so the hanzi glob
``dist/ko_loc_*.json`` never picks it up.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.io import dumps, write_json_atomic  # noqa: E402
from lib.loc_validate import validate_hanzi_loc, validate_key_set, validate_words_loc  # noqa: E402
from lib.schema_check import schema_errors  # noqa: E402

SETS = ("level7_9", "ext_simp", "trad_only", "words")
IN_RE = re.compile(r"^in_(\d{3})\.json$")


def _strict_load(path: Path) -> Any:
    """Strict JSON: no code fences / BOM / NaN; duplicate keys are rejected."""
    text = path.read_text(encoding="utf-8")
    if text.startswith("﻿"):
        raise ValueError("BOM not allowed")

    def no_dups(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError(f"duplicate key {k!r}")
            d[k] = v
        return d

    def bad_const(x):
        raise ValueError(f"invalid constant {x}")

    return json.loads(text, object_pairs_hook=no_dups, parse_constant=bad_const)


def item_key(set_name: str, item: Dict[str, Any]) -> str:
    return item["entry"] if set_name == "words" else item["char"]


def validate_batch(set_name: str, inp: Dict[str, Any], loc: Any, trad_only_chars: Optional[Set[str]] = None) -> List[str]:
    errs = schema_errors("loc_words" if set_name == "words" else "loc_hanzi", loc, limit=20)
    if not isinstance(loc, dict):
        return errs or ["loc file must be a JSON object"]
    items = inp["items"]
    errs += validate_key_set([item_key(set_name, it) for it in items], list(loc))
    for it in items:
        k = item_key(set_name, it)
        if k not in loc:
            continue
        if set_name == "words":
            errs += validate_words_loc(it, loc[k])
        else:
            errs += validate_hanzi_loc(it, loc[k], trad_only_chars)
    return errs


def scan(set_name: str, batches_dir: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    d = batches_dir / set_name
    rows: List[Dict[str, Any]] = []
    manifest = {}
    if (d / "manifest.json").exists():
        manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    trad_only_chars: Set[str] = set()
    for p in sorted(d.glob("in_*.json")) if d.exists() else []:
        m = IN_RE.match(p.name)
        if not m:
            continue
        n = int(m.group(1))
        inp = json.loads(p.read_text(encoding="utf-8"))
        loc_path = d / f"loc_{n:03d}.json"  # *.tmp files are never considered
        row: Dict[str, Any] = {"batch_no": n, "in": p, "loc": loc_path, "status": "pending", "errors": [],
                               "input": inp, "data": None}
        if loc_path.exists():
            try:
                data = _strict_load(loc_path)
            except Exception as e:
                row.update(status="invalid", errors=[f"JSON parse error: {e}"])
            else:
                errs = validate_batch(set_name, inp, data, trad_only_chars or None)
                row.update(status="invalid" if errs else "done", errors=errs, data=data)
        rows.append(row)
    return rows, manifest


def merge(rows: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    merged: Dict[str, Any] = {}
    errs: List[str] = []
    for r in rows:
        if r["status"] != "done":
            continue
        for k, v in r["data"].items():
            if k in merged:
                errs.append(f"duplicate key {k!r} in batch {r['batch_no']:03d}")
                continue
            merged[k] = v
    return merged, errs


def validate_single(set_name: str, path: Path, batches_dir: Path) -> int:
    m = re.match(r"^loc_(\d{3})\.json(\.tmp)?$", path.name)
    if not m:
        print(f"ERROR: {path.name} is not a loc_NNN.json file")
        return 1
    inp_path = path.parent / f"in_{m.group(1)}.json"
    if not inp_path.exists():
        inp_path = batches_dir / set_name / f"in_{m.group(1)}.json"
    try:
        inp = json.loads(inp_path.read_text(encoding="utf-8"))
        data = _strict_load(path)
    except Exception as e:
        print(f"INVALID: {e}")
        return 1
    errs = validate_batch(set_name, inp, data)
    if errs:
        print(f"INVALID: {path} ({len(errs)} errors)")
        for e in errs[:60]:
            print(" -", e)
        return 1
    print(f"VALID: {path} ({len(data)} entries)")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, choices=SETS)
    ap.add_argument("--batches-dir", type=Path, default=Path("batches"))
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--validate-only", type=Path, default=None)
    args = ap.parse_args(argv)

    if args.validate_only:
        return validate_single(args.set, args.validate_only, args.batches_dir)

    rows, manifest = scan(args.set, args.batches_dir)
    status = {s: [r["batch_no"] for r in rows if r["status"] == s] for s in ("done", "invalid", "pending")}
    if args.status:
        if args.json:
            print(json.dumps({"set": args.set, "batch_total": manifest.get("batch_total", len(rows)), **status}))
        else:
            print(f"{args.set}: {len(status['done'])} done, {len(status['invalid'])} invalid, "
                  f"{len(status['pending'])} pending (of {len(rows)})")
            for r in rows:
                if r["status"] == "invalid":
                    print(f"  invalid {r['batch_no']:03d}: {r['errors'][0]}")
        return 0

    if not rows:
        print(f"ERROR: no in_NNN.json batches under {args.batches_dir / args.set}")
        return 1
    merged, dup_errs = merge(rows)
    out = args.out or (Path("dist/words_ko_loc.json") if args.set == "words" else Path(f"dist/ko_loc_{args.set}.json"))
    manifest_errors = []
    if args.strict:
        items = [item for row in rows for item in row["input"]["items"]]
        signature = hashlib.sha256(dumps(items).encode("utf-8")).hexdigest()
        if (manifest.get("set") != args.set or manifest.get("batch_total") != len(rows)
                or manifest.get("item_count") != len(items) or manifest.get("items_sha256") != signature
                or [row["batch_no"] for row in rows] != list(range(1, len(rows) + 1))):
            manifest_errors.append("batch inputs differ from the exported manifest")
    report = {
        "set": args.set, **status, "duplicates": dup_errs, "manifest_errors": manifest_errors, "merged": len(merged),
        "invalid_details": {f"{r['batch_no']:03d}": r["errors"][:50] for r in rows if r["status"] == "invalid"},
        "examples_source_none": [it["char"] for r in rows if args.set != "words"
                                 for it in r["input"]["items"] if it.get("examples_source") == "none"],
    }
    write_json_atomic(args.report or Path(f"dist/merge_report_{args.set}.json"), report, minify=False)
    if dup_errs or manifest_errors:
        for e in (dup_errs + manifest_errors)[:20]:
            print(" -", e)
        return 1
    if args.strict and (status["invalid"] or status["pending"]):
        print("ERROR: --strict and some batches are invalid or pending")
        return 1
    write_json_atomic(out, merged)
    print(f"Merged {len(merged)} entries from {len(status['done'])} batches -> {out} "
          f"({len(status['invalid'])} invalid, {len(status['pending'])} pending)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
