#!/usr/bin/env python3
"""
Merge 50-char Korean localization batch JSON files (loc_*.json) into a single
level localization file (e.g. dist/ko_loc_level1.json).

Usage:
  python3 scripts/merge_ko_batches.py --in-dir batches/level1 --out dist/ko_loc_level1.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict


def merge_batches(in_dir: Path, pattern: str = "loc_*.json") -> Dict[str, Any]:
    files = sorted(in_dir.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No batch files matching '{pattern}' in {in_dir}")

    merged: Dict[str, Any] = {}
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{f} must contain a JSON object keyed by char.")
        for ch, val in data.items():
            if ch in merged:
                raise ValueError(f"Duplicate char '{ch}' found while merging {f}")
            merged[ch] = val
    return merged


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Merge Korean localization batch JSON files.")
    parser.add_argument("--in-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pattern", type=str, default="loc_*.json")
    args = parser.parse_args()

    merged = merge_batches(args.in_dir, args.pattern)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Merged {len(merged)} localized characters -> {args.out}")
