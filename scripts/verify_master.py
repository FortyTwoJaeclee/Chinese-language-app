#!/usr/bin/env python3
"""
Automated QA Validator for master_hsk30_2025.json
Checks:
1. Duplicate character count == 0
2. Coordinate bounds within [-50, 1074] after Y-inversion
3. strokes count == medians count == stroke_vectors count == stroke_count
4. 1:N traditional variants completeness (no TODO placeholders)
5. Polyphone flag consistency (is_polyphone == (len(readings) > 1))
"""

import json
import sys
from pathlib import Path


def validate_master(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    errors: list[str] = []

    meta = data.get("meta", {})
    if meta.get("coordinate_system", {}).get("origin") != "top-left":
        errors.append("META: coordinate_system.origin must be 'top-left'.")

    chars = data.get("characters", [])
    if meta.get("total_characters") != len(chars):
        errors.append(f"META: total_characters ({meta.get('total_characters')}) != actual ({len(chars)}).")

    seen = set()
    for c in chars:
        ch = c["char"]
        if ch in seen:
            errors.append(f"DUP: Duplicate character '{ch}' (id={c['id']}).")
        seen.add(ch)

        g = c["geometry"]
        n_s = len(g["strokes"])
        n_m = len(g["medians"])
        n_v = len(g["stroke_vectors"])
        if not (n_s == n_m == n_v == c["stroke_count"]):
            errors.append(
                f"GEOM({ch}): count mismatch strokes={n_s}, medians={n_m}, vectors={n_v}, stroke_count={c['stroke_count']}"
            )

        for si, med in enumerate(g["medians"]):
            if len(med) < 2:
                errors.append(f"MEDIAN({ch}#{si+1}): needs >= 2 points.")
            for x, y in med:
                if not (-50 <= x <= 1074 and -50 <= y <= 1074):
                    errors.append(f"BOUNDS({ch}#{si+1}): point ({x}, {y}) out of normalized 0..1024 range.")

        expected_poly = len(c["readings"]) > 1
        if c["is_polyphone"] != expected_poly:
            errors.append(f"POLY({ch}): is_polyphone={c['is_polyphone']} != {expected_poly}.")

        expected_1n = len(c["traditional_variants"]) > 1
        if c["qa_flags"]["has_1_to_n_traditional"] != expected_1n:
            errors.append(f"1TO_N({ch}): qa_flags.has_1_to_n_traditional mismatch.")

        for tv in c["traditional_variants"]:
            if "TODO" in tv["hun_eum_ko"]:
                errors.append(f"LOC({ch}->{tv['trad']}): unlocalized hun_eum_ko.")

        for r in c["readings"]:
            for m in r["modern_meanings_ko"]:
                if "TODO" in m:
                    errors.append(f"LOC({ch}): unlocalized modern_meanings_ko.")

    return errors


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("master_hsk30_2025_sample.json")
    errs = validate_master(target)
    if errs:
        print(f"VALIDATION FAILED ({len(errs)} errors):")
        for e in errs:
            print(" -", e)
        sys.exit(1)
    print(f"VALIDATION PASSED: {target} (0 errors)")
