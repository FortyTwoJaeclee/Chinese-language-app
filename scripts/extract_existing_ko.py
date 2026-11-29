#!/usr/bin/env python3
"""Extract the existing (v1 or v2) HSK 1-6 Korean localization into ``dist/ko_loc_level{N}.json``.

    python3 scripts/extract_existing_ko.py --in-dir pwa/data --out-dir dist [--levels 1 2 3 4 5 6]
            [--git-rev 93b7d07] [--compare-with pwa/data]

``--compare-with`` is the no-retranslation guarantee: it exits 0 only if, for every
character, all ``modern_meanings_ko`` / ``usage_note_ko`` / ``examples`` and the
``hun_eum_ko`` / ``distinction_note_ko`` of every traditional form still kept in the
compared (v2) files are byte-identical to the source.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.constants import V1_LEVEL_COUNTS  # noqa: E402
from lib.io import read_json, write_json_atomic  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]


def _dump(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=False, separators=(",", ":"))


def load_level(in_dir: Path, level: int, git_rev: Optional[str] = None, repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    name = f"hsk_level_{level}.json"
    if git_rev:
        rel = (Path(in_dir) / name).as_posix()
        if Path(in_dir).is_absolute():
            rel = (Path(in_dir) / name).resolve().relative_to(repo_root.resolve()).as_posix()
        out = subprocess.run(["git", "-C", str(repo_root), "show", f"{git_rev}:{rel}"], check=True,
                             capture_output=True)
        return json.loads(out.stdout.decode("utf-8"))
    return json.loads((Path(in_dir) / name).read_text(encoding="utf-8"))


def record_to_loc(c: Dict[str, Any]) -> Dict[str, Any]:
    tv = {}
    for t in c.get("traditional_variants", []):
        tv[t["trad"]] = {"hun_eum_ko": t["hun_eum_ko"], "distinction_note_ko": t.get("distinction_note_ko")}
    fields = {
        "readings": c["readings"],
        "traditional_variants": tv,
        "examples": c["examples"],
        "has_meaning_divergence_ko_zh": bool(c.get("qa_flags", {}).get("has_meaning_divergence_ko_zh", False)),
        "verified_human": bool(c.get("qa_flags", {}).get("verified_human", False)),
    }
    if c.get("category") == "traditional_only":
        fields.update(hun_eum_ko=c["hun_eum_ko"], distinction_note_ko=c["distinction_note_ko"])
    return fields


def extract_catalog(catalog: Path, out_dir: Path) -> None:
    """Recover published translations on a clean checkout, keeping sense IDs intact."""
    root = catalog.parent.parent
    data = read_json(catalog)
    hanzi = {}
    for chunk in data["chunks"]:
        for rec in read_json(root / chunk["file"])["characters"]:
            hanzi[rec["char"]] = record_to_loc(rec)
    words = {}
    for chunk in data["word_chunks"]:
        for rec in read_json(root / chunk["file"])["words"]:
            words[rec["entry"]] = {k: rec[k] for k in ("meanings_ko", "usage_note_ko")}
    write_json_atomic(out_dir / "hanzi.json", hanzi)
    write_json_atomic(out_dir / "words.json", words)
    print(f"Recovered {len(hanzi)} published hanzi and {len(words)} word entries in {out_dir}.")


def extract(data: Dict[str, Any], level: int, check_count: bool = True) -> Dict[str, Any]:
    chars = data["characters"]
    if check_count and len(chars) != V1_LEVEL_COUNTS[level]:
        raise SystemExit(f"ERROR: level {level} has {len(chars)} characters, expected {V1_LEVEL_COUNTS[level]}")
    loc: Dict[str, Any] = {}
    for c in chars:
        entry = record_to_loc(c)
        if "TODO" in _dump(entry):
            raise SystemExit(f"ERROR: level {level} character {c['char']} contains TODO text")
        if c["char"] in loc:
            raise SystemExit(f"ERROR: duplicate character {c['char']} in level {level}")
        loc[c["char"]] = entry
    return loc


def compare(src: Dict[str, Any], v2_chars: Dict[str, Dict[str, Any]]) -> List[str]:
    """Return differences between the source localization and v2 records."""
    errs: List[str] = []
    for ch, loc in src.items():
        rec = v2_chars.get(ch)
        if rec is None:
            errs.append(f"{ch}: missing from compared data")
            continue
        a = [(r["modern_meanings_ko"], r.get("usage_note_ko")) for r in loc["readings"]]
        b = [(r["modern_meanings_ko"], r.get("usage_note_ko")) for r in rec["readings"]]
        if _dump(a) != _dump(b):
            errs.append(f"{ch}: readings modern_meanings_ko/usage_note_ko differ")
        if _dump(loc["examples"]) != _dump(rec["examples"]):
            errs.append(f"{ch}: examples differ")
        for t in rec.get("traditional_variants", []):
            s = loc["traditional_variants"].get(t["trad"])
            if s is None:
                errs.append(f"{ch}: kept traditional form {t['trad']} has no source localization")
                continue
            if s["hun_eum_ko"] != t["hun_eum_ko"] or s.get("distinction_note_ko") != t.get("distinction_note_ko"):
                errs.append(f"{ch}->{t['trad']}: hun_eum_ko/distinction_note_ko differ")
    return errs


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in-dir", type=Path, default=Path("pwa/data"))
    ap.add_argument("--out-dir", type=Path, default=Path("dist"))
    ap.add_argument("--levels", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6])
    ap.add_argument("--git-rev", default=None, help="read sources via `git show REV:<in-dir>/hsk_level_N.json`")
    ap.add_argument("--compare-with", type=Path, default=None, help="v2 directory to compare against")
    ap.add_argument("--catalog", type=Path, help="extract all published chunks as hanzi.json and words.json")
    args = ap.parse_args(argv)
    if args.catalog:
        extract_catalog(args.catalog, args.out_dir)
        return 0

    total = 0
    all_errs: List[str] = []
    for lvl in args.levels:
        data = load_level(args.in_dir, lvl, args.git_rev)
        loc = extract(data, lvl)
        total += len(loc)
        out = args.out_dir / f"ko_loc_level{lvl}.json"
        write_json_atomic(out, loc)
        print(f"  level {lvl}: {len(loc)} characters -> {out}")
        if args.compare_with is not None:
            v2 = json.loads((args.compare_with / f"hsk_level_{lvl}.json").read_text(encoding="utf-8"))
            v2_chars = {c["char"]: c for c in v2["characters"]}
            errs = compare(loc, v2_chars)
            print(f"  compare level {lvl}: {len(loc)} characters, {len(errs)} differences")
            all_errs += errs
    expected = sum(V1_LEVEL_COUNTS[lvl] for lvl in args.levels)
    if total != expected:
        print(f"ERROR: extracted {total} characters, expected {expected}")
        return 1
    print(f"Extracted {total} localized characters.")
    if args.compare_with is not None:
        if all_errs:
            print(f"COMPARE FAILED ({len(all_errs)} differences):")
            for e in all_errs[:50]:
                print("  -", e)
            return 1
        print(f"COMPARE PASSED: {total} characters byte-identical (meanings, notes, examples, kept hun_eum).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
