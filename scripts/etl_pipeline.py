#!/usr/bin/env python3
"""
HSK 3.0 (2025) Dual-Target Master ETL Pipeline
----------------------------------------------
Stage 1: Ingest SSOT from krmanik/HSK-3.0 (New HSK 2025 Hanzi & Handwritten lists)
Stage 2: Join drkameleon (examples/pinyin/freq only; ignore level tags),
         Unicode Unihan (kTraditionalVariant, kHangul),
         Make Me a Hanzi (strokes, medians) with build-time Y-axis normalization.
Stage 3: Export/merge 50-char Korean localization batches with strict schema validation.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

RAW_ASCENT = 900.0
TOKEN_RE = re.compile(r"[MmLlHhVvQqCcTtSsAaZz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")

# Command parameter counts per SVG spec
CMD_ARITY = {
    "M": 2, "m": 2,
    "L": 2, "l": 2,
    "H": 1, "h": 1,
    "V": 1, "v": 1,
    "Q": 4, "q": 4,
    "C": 6, "c": 6,
    "T": 2, "t": 2,
    "S": 4, "s": 4,
    "A": 7, "a": 7,
    "Z": 0, "z": 0,
}


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def normalize_svg_path_y(raw_path: str, ascent: float = RAW_ASCENT) -> str:
    """
    Transform a Make Me a Hanzi SVG path from font space (Y-up, ascent=900)
    to standard top-left viewport space (0..1024, Y-down):
        absolute y' = ascent - y
        relative dy' = -dy
    Handles chained implicit coordinates and all standard SVG path commands.
    """
    tokens = TOKEN_RE.findall(raw_path)
    out: List[str] = []
    idx = 0
    current_cmd: Optional[str] = None

    while idx < len(tokens):
        tok = tokens[idx]
        if tok in CMD_ARITY:
            current_cmd = tok
            idx += 1
            if current_cmd in ("Z", "z"):
                out.append(current_cmd)
                continue
        elif current_cmd is None:
            raise ValueError(f"Malformed SVG path: unexpected token '{tok}' before command.")

        arity = CMD_ARITY[current_cmd]
        if idx + arity > len(tokens):
            raise ValueError(f"Incomplete parameters for SVG command '{current_cmd}'.")

        nums = [float(tokens[idx + k]) for k in range(arity)]
        idx += arity
        is_abs = current_cmd.isupper()

        if current_cmd in ("M", "m", "L", "l", "T", "t"):
            x, y = nums
            y_new = (ascent - y) if is_abs else -y
            out.append(f"{current_cmd} {_fmt_num(x)} {_fmt_num(y_new)}")
            # SVG spec: subsequent coordinate pairs after M/m are implicit L/l
            if current_cmd == "M":
                current_cmd = "L"
            elif current_cmd == "m":
                current_cmd = "l"
        elif current_cmd in ("H", "h"):
            out.append(f"{current_cmd} {_fmt_num(nums[0])}")
        elif current_cmd in ("V", "v"):
            y_new = (ascent - nums[0]) if is_abs else -nums[0]
            out.append(f"{current_cmd} {_fmt_num(y_new)}")
        elif current_cmd in ("Q", "q", "S", "s"):
            x1, y1, x2, y2 = nums
            y1_new = (ascent - y1) if is_abs else -y1
            y2_new = (ascent - y2) if is_abs else -y2
            out.append(
                f"{current_cmd} {_fmt_num(x1)} {_fmt_num(y1_new)} {_fmt_num(x2)} {_fmt_num(y2_new)}"
            )
        elif current_cmd in ("C", "c"):
            x1, y1, x2, y2, x3, y3 = nums
            y1_new = (ascent - y1) if is_abs else -y1
            y2_new = (ascent - y2) if is_abs else -y2
            y3_new = (ascent - y3) if is_abs else -y3
            out.append(
                f"{current_cmd} {_fmt_num(x1)} {_fmt_num(y1_new)} "
                f"{_fmt_num(x2)} {_fmt_num(y2_new)} {_fmt_num(x3)} {_fmt_num(y3_new)}"
            )
        elif current_cmd in ("A", "a"):
            rx, ry, rot, large_arc, sweep, x, y = nums
            y_new = (ascent - y) if is_abs else -y
            sweep_new = 0 if int(round(sweep)) == 1 else 1
            out.append(
                f"{current_cmd} {_fmt_num(rx)} {_fmt_num(ry)} {_fmt_num(-rot)} "
                f"{int(round(large_arc))} {sweep_new} {_fmt_num(x)} {_fmt_num(y_new)}"
            )

    return " ".join(out)


def normalize_medians(
    raw_medians: List[List[List[float]]], ascent: float = RAW_ASCENT
) -> Tuple[List[List[List[float]]], List[Dict[str, Any]]]:
    """
    Transform raw Make Me a Hanzi median polylines into standard top-left 0..1024 space
    and pre-compute stroke direction vectors for PWA grading and arrow indicators.
    """
    norm_medians: List[List[List[float]]] = []
    vectors: List[Dict[str, Any]] = []

    for stroke_pts in raw_medians:
        transformed = [[round(float(x), 2), round(ascent - float(y), 2)] for x, y in stroke_pts]
        norm_medians.append(transformed)

        total_len = 0.0
        for i in range(1, len(transformed)):
            dx = transformed[i][0] - transformed[i - 1][0]
            dy = transformed[i][1] - transformed[i - 1][1]
            total_len += math.hypot(dx, dy)

        start = transformed[0]
        end = transformed[-1]
        dx_net = end[0] - start[0]
        dy_net = end[1] - start[1]
        angle_deg = round(math.degrees(math.atan2(dy_net, dx_net)), 2)

        vectors.append({
            "start": start,
            "end": end,
            "length": round(total_len, 2),
            "angle_deg": angle_deg,
        })

    return norm_medians, vectors


def parse_unihan_readings(path: Path) -> Dict[str, List[str]]:
    """Parse Unihan_Readings.txt and return {char: [kHangul readings]}."""
    khangul_map: Dict[str, List[str]] = {}
    if not path.exists():
        return khangul_map
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1] == "kHangul":
            ch = chr(int(parts[0][2:], 16))
            # Example: "발:0E" -> "발"
            readings = [token.split(":")[0] for token in parts[2].split()]
            khangul_map[ch] = list(dict.fromkeys(readings))
    return khangul_map


def parse_unihan_variants(path: Path) -> Dict[str, List[str]]:
    """Parse Unihan_Variants.txt and return {simplified_char: [traditional_chars]}."""
    trad_map: Dict[str, List[str]] = {}
    if not path.exists():
        return trad_map
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1] == "kTraditionalVariant":
            ch = chr(int(parts[0][2:], 16))
            trads = []
            for token in parts[2].split():
                cp = token.split("<")[0]
                if cp.startswith("U+"):
                    trads.append(chr(int(cp[2:], 16)))
            if trads:
                trad_map[ch] = list(dict.fromkeys(trads))
    return trad_map


def load_makemeahanzi(graphics_path: Path, dict_path: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    graphics: Dict[str, Any] = {}
    dictionary: Dict[str, Any] = {}
    if graphics_path.exists():
        for line in graphics_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                graphics[obj["character"]] = obj
    if dict_path.exists():
        for line in dict_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                dictionary[obj["character"]] = obj
    return graphics, dictionary


def load_drkameleon_index(complete_json_path: Path) -> Dict[str, List[Dict[str, Any]]]:
    """
    Index drkameleon complete.json strictly as a dictionary/example lookup source.
    IMPORTANT: Level tags from drkameleon are intentionally ignored to prevent
    HSK 3.0 (2021) vs HSK 3.0 (2025) version collision.
    """
    char_to_words: Dict[str, List[Dict[str, Any]]] = {}
    if not complete_json_path.exists():
        return char_to_words
    entries = json.loads(complete_json_path.read_text(encoding="utf-8"))
    for entry in entries:
        word = entry.get("simplified", "")
        freq = entry.get("frequency") or 999999
        forms = entry.get("forms", [])
        if not word or not forms:
            continue
        first_form = forms[0]
        rec = {
            "word": word,
            "trad_word": first_form.get("traditional", word),
            "pinyin": first_form.get("transcriptions", {}).get("pinyin", ""),
            "pinyin_numeric": first_form.get("transcriptions", {}).get("numeric", ""),
            "meanings_en": first_form.get("meanings", []),
            "pos": entry.get("pos", []),
            "frequency": freq,
            "radical": entry.get("radical", ""),
        }
        for ch in set(word):
            char_to_words.setdefault(ch, []).append(rec)
    for ch in char_to_words:
        char_to_words[ch].sort(key=lambda r: (len(r["word"]) == 1, r["frequency"]))
    return char_to_words


def load_ssot_hsk2025(
    hsk_root: Path, levels: List[int]
) -> List[Dict[str, Any]]:
    """
    Load Single Source of Truth (SSOT) character & handwritten lists strictly from
    raw_data/HSK-3.0/New HSK (2025)/.
    Never reads New HSK (2021) or drkameleon level tags.
    """
    base_2025 = hsk_root / "New HSK (2025)"
    hanzi_dir = base_2025 / "HSK Hanzi"
    hw_dir = base_2025 / "HSK Handwritten"

    # Load handwritten set for requested levels
    handwritten_set: set[str] = set()
    hw_files: List[Path] = []
    if any(lvl in (1, 2) for lvl in levels):
        hw_files.append(hw_dir / "HSK_Level_1-2_handwritten.txt")
    for lvl in levels:
        if lvl in (3, 4, 5, 6):
            hw_files.append(hw_dir / f"HSK_Level_{lvl}_handwritten.txt")
    if any(lvl >= 7 for lvl in levels):
        hw_files.append(hw_dir / "HSK_Level_7-9_handwritten.txt")

    for p in hw_files:
        if not p.exists():
            raise FileNotFoundError(f"Missing New HSK (2025) handwritten file: {p}")
        for line in p.read_text(encoding="utf-8").splitlines():
            ch = line.strip().lstrip("\ufeff")
            if len(ch) == 1:
                handwritten_set.add(ch)

    ssot_chars: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for lvl in sorted(set(levels)):
        if lvl in (1, 2, 3, 4, 5, 6):
            p = hanzi_dir / f"HSK_Level_{lvl}_hanzi.txt"
        else:
            p = hanzi_dir / "HSK_Level_7-9_hanzi.txt"
        if not p.exists():
            raise FileNotFoundError(f"Missing New HSK (2025) hanzi file: {p}")
        for line in p.read_text(encoding="utf-8").splitlines():
            ch = line.strip().lstrip("\ufeff")
            if len(ch) != 1 or ch in seen:
                continue
            seen.add(ch)
            ssot_chars.append({
                "char": ch,
                "hsk_level": lvl,
                "is_handwritten": ch in handwritten_set,
            })

    return ssot_chars


def build_master_skeleton(
    ssot_chars: List[Dict[str, Any]],
    graphics: Dict[str, Any],
    mmah_dict: Dict[str, Any],
    khangul_map: Dict[str, List[str]],
    trad_map: Dict[str, List[str]],
    word_index: Dict[str, List[Dict[str, Any]]],
    ko_localization: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assemble the complete master_hsk30_2025.json object."""
    ko_localization = ko_localization or {}
    seen_chars = set()
    records: List[Dict[str, Any]] = []

    for idx, item in enumerate(ssot_chars, start=1):
        ch = item["char"]
        if ch in seen_chars:
            continue
        seen_chars.add(ch)

        gfx = graphics.get(ch)
        d_info = mmah_dict.get(ch, {})
        svg_missing = gfx is None

        if gfx:
            norm_strokes = [normalize_svg_path_y(p) for p in gfx["strokes"]]
            norm_medians, stroke_vectors = normalize_medians(gfx["medians"])
        else:
            norm_strokes, norm_medians, stroke_vectors = [], [], []

        trads = trad_map.get(ch, [ch])
        loc = ko_localization.get(ch, {})

        trad_variants_out = []
        for t in trads:
            t_loc = loc.get("traditional_variants", {}).get(t, {})
            trad_variants_out.append({
                "trad": t,
                "is_same_as_simplified": (t == ch),
                "unihan_khangul": khangul_map.get(t, khangul_map.get(ch, [])),
                "hun_eum_ko": t_loc.get("hun_eum_ko", "TODO"),
                "distinction_note_ko": t_loc.get("distinction_note_ko"),
            })

        # Select top 3 multi-character example words from drkameleon (fallback to single-char)
        all_words = word_index.get(ch, [])
        candidates = [w for w in all_words if len(w["word"]) >= 2][:3]
        if not candidates and all_words:
            candidates = all_words[:1]
        if "examples" in loc:
            examples_out = loc["examples"]
        else:
            examples_out = [
                {
                    "word": w["word"],
                    "trad_word": w["trad_word"],
                    "pinyin": w["pinyin"],
                    "meaning_ko": "TODO: " + "; ".join(w["meanings_en"][:2]),
                }
                for w in candidates
            ]

        freq_rank = item.get("frequency_rank")
        if freq_rank is None and all_words:
            single = [w["frequency"] for w in all_words if w["word"] == ch and w["frequency"] < 999999]
            if single:
                freq_rank = int(min(single))
            else:
                valid = [w["frequency"] for w in all_words if w["frequency"] < 999999]
                if valid:
                    freq_rank = int(min(valid))

        readings_out = loc.get("readings") or [
            {
                "pinyin": py,
                "pinyin_numeric": "",
                "modern_meanings_ko": ["TODO: " + d_info.get("definition", "")],
                "pos": [],
                "usage_note_ko": None,
            }
            for py in (d_info.get("pinyin") or [""])
        ]

        records.append({
            "id": len(records) + 1,
            "char": ch,
            "codepoint": f"U+{ord(ch):04X}",
            "hsk_level": int(item["hsk_level"]),
            "is_handwritten": bool(item.get("is_handwritten", False)),
            "frequency_rank": freq_rank,
            "radical": d_info.get("radical") or item.get("radical") or ch,
            "stroke_count": len(norm_strokes) if norm_strokes else int(item.get("stroke_count", 0)),
            "is_polyphone": len(readings_out) > 1,
            "readings": readings_out,
            "traditional_variants": trad_variants_out,
            "examples": examples_out,
            "geometry": {
                "viewBox": "0 0 1024 1024",
                "strokes": norm_strokes,
                "medians": norm_medians,
                "stroke_vectors": stroke_vectors,
            },
            "qa_flags": {
                "has_1_to_n_traditional": len(trad_variants_out) > 1,
                "has_meaning_divergence_ko_zh": bool(loc.get("has_meaning_divergence_ko_zh", False)),
                "svg_missing": svg_missing,
                "verified_human": bool(loc.get("verified_human", False)),
            },
        })

    return {
        "meta": {
            "schema_version": "1.0.0",
            "ssot_source": "krmanik/HSK-3.0 (New HSK 2025)",
            "hsk_standard": "HSK 3.0 (2025)",
            "coordinate_system": {
                "origin": "top-left",
                "width": 1024,
                "height": 1024,
                "y_axis_inverted_from_raw": True,
                "raw_transform_formula": "y_norm = 900 - y_raw",
            },
            "total_characters": len(records),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "characters": records,
    }


def export_localization_batches(master: Dict[str, Any], out_dir: Path, batch_size: int = 50) -> List[Path]:
    """Slice unlocalized entries into deterministic 50-char LLM batch payloads."""
    out_dir.mkdir(parents=True, exist_ok=True)
    chars = master["characters"]
    created: List[Path] = []
    for start in range(0, len(chars), batch_size):
        chunk = chars[start : start + batch_size]
        payload = [
            {
                "id": c["id"],
                "char": c["char"],
                "hsk_level": c["hsk_level"],
                "readings_hint": [r["pinyin"] for r in c["readings"]],
                "traditional_candidates": [
                    {"trad": tv["trad"], "unihan_khangul": tv["unihan_khangul"]}
                    for tv in c["traditional_variants"]
                ],
                "examples_hint": c["examples"],
            }
            for c in chunk
        ]
        batch_path = out_dir / f"ko_batch_{start+1:04d}_{start+len(chunk):04d}.json"
        batch_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        created.append(batch_path)
    return created


def load_ko_localizations(paths: Optional[List[Path]]) -> Dict[str, Any]:
    """Merge one or more Korean localization JSON dictionaries keyed by simplified char."""
    merged: Dict[str, Any] = {}
    if not paths:
        return merged
    for p in paths:
        if not p.exists():
            raise FileNotFoundError(f"Missing localization file: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"Localization file {p} must be a JSON object keyed by char.")
        merged.update(data)
    return merged


def print_summary(master: Dict[str, Any], out_path: Path) -> None:
    chars = master["characters"]
    by_level: Dict[int, Dict[str, int]] = {}
    svg_missing_list: List[str] = []
    count_1n = 0
    count_poly = 0

    for c in chars:
        lvl = c["hsk_level"]
        slot = by_level.setdefault(lvl, {"total": 0, "handwritten": 0})
        slot["total"] += 1
        if c["is_handwritten"]:
            slot["handwritten"] += 1
        if c["qa_flags"]["svg_missing"]:
            svg_missing_list.append(c["char"])
        if c["qa_flags"]["has_1_to_n_traditional"]:
            count_1n += 1
        if c["is_polyphone"]:
            count_poly += 1

    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    print("=== ETL Summary ===")
    for lvl in sorted(by_level):
        s = by_level[lvl]
        print(f"  HSK {lvl}: {s['total']} chars (is_handwritten={s['handwritten']})")
    print(f"  Total: {len(chars)} chars")
    print(f"  svg_missing ({len(svg_missing_list)}): {svg_missing_list}")
    print(f"  has_1_to_n_traditional: {count_1n}")
    print(f"  is_polyphone: {count_poly}")
    print(f"  Output: {out_path} ({size_bytes:,} bytes / {size_bytes / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HSK 3.0 (2025) Dual-Target ETL Pipeline")
    parser.add_argument("--data-dir", type=Path, default=Path("./raw_data"))
    parser.add_argument("--out", type=Path, default=Path("./dist/master_hsk30_2025_raw.json"))
    parser.add_argument("--levels", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6])
    parser.add_argument("--minify", action="store_true", help="Write compact minified JSON")
    parser.add_argument("--export-batches", type=Path, default=None, help="Export localization batches to directory")
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--ko-loc", type=Path, nargs="*", default=None, help="Korean localization JSON file(s) to merge")
    args = parser.parse_args()

    ssot_chars = load_ssot_hsk2025(args.data_dir / "HSK-3.0", args.levels)
    graphics, mmah_dict = load_makemeahanzi(
        args.data_dir / "makemeahanzi" / "graphics.txt",
        args.data_dir / "makemeahanzi" / "dictionary.txt",
    )
    khangul_map = parse_unihan_readings(args.data_dir / "unihan" / "Unihan_Readings.txt")
    trad_map = parse_unihan_variants(args.data_dir / "unihan" / "Unihan_Variants.txt")
    word_index = load_drkameleon_index(args.data_dir / "drkameleon" / "complete.json")
    ko_loc = load_ko_localizations(args.ko_loc)

    master = build_master_skeleton(
        ssot_chars=ssot_chars,
        graphics=graphics,
        mmah_dict=mmah_dict,
        khangul_map=khangul_map,
        trad_map=trad_map,
        word_index=word_index,
        ko_localization=ko_loc,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.minify:
        args.out.write_text(
            json.dumps(master, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    else:
        args.out.write_text(
            json.dumps(master, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    print_summary(master, args.out)

    if args.export_batches is not None:
        created = export_localization_batches(master, args.export_batches, batch_size=args.batch_size)
        print(f"  Exported {len(created)} batch files to {args.export_batches}")
