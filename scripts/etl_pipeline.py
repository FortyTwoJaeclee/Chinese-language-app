#!/usr/bin/env python3
"""HSK 3.0 (2025) hanzi ETL — 9,574 characters in three categories (§3.4).

    build           --data-dir raw_data --out dist/master_all.json [--ko-loc FILE...]
                    [--categories hsk ext_simp traditional_only]
    export-batches  --master dist/master_all.json --set {level7_9,ext_simp,trad_only}
                    --out-dir batches/<set> [--batch-size 50] [--force]
    split           --master dist/master_all.json --pwa-dir pwa [--require-complete]
                    [--max-chunk-bytes 3145728]

Exit codes: 0 ok · 1 validation/consistency failure · 2 SSOT / source integrity failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.geometry import normalize_medians, normalize_svg_path_y  # noqa: E402,F401  (re-exported)
from lib.io import dumps, read_json, write_json_atomic  # noqa: E402
from lib.pinyin import marks_to_numeric  # noqa: E402
from lib.sources import (  # noqa: E402
    Cedict, cedict_definitions, load_cedict, load_drkameleon, load_freq_sim, load_mmah, load_ssot_hanzi, unihan_dir,
)
from lib.unihan import (  # noqa: E402
    Unihan, is_traditional_only, load_unihan, resolve_simplified_ref, traditional_variants_for,
)

INF = float("inf")
BATCH_SETS = {"level7_9": "hsk", "ext_simp": "ext_simp", "trad_only": "traditional_only"}


class SourceError(Exception):
    pass


# =============================================================== loading

def load_ko_localizations(paths: Optional[List[Path]]) -> Dict[str, Any]:
    merged: Dict[str, Any] = {}
    for p in paths or []:
        if not Path(p).exists():
            raise FileNotFoundError(f"Missing localization file: {p}")
        data = read_json(p)
        if not isinstance(data, dict):
            raise ValueError(f"Localization file {p} must be a JSON object keyed by char.")
        merged.update(data)
    return merged


def classify(ssot: List[Dict[str, Any]], graphics: Dict[str, Any], u: Unihan) -> Dict[str, List[str]]:
    hsk = [s["char"] for s in ssot]
    hset = set(hsk)
    missing = [c for c in hsk if c not in graphics]
    if missing:
        raise SourceError(f"{len(missing)} HSK characters have no Make Me a Hanzi graphics: {''.join(missing[:30])}")
    rest = [c for c in graphics if c not in hset]
    trad = [c for c in rest if is_traditional_only(c, u.ksimp)]
    tset = set(trad)
    ext = [c for c in rest if c not in tset]
    return {"hsk": hsk, "ext_simp": ext, "traditional_only": trad}


def _cedict_char_index(cedict: Cedict) -> Dict[str, List[str]]:
    idx: Dict[str, List[str]] = {}
    for w in cedict.by_simp:
        if len(w) >= 2:
            for ch in set(w):
                idx.setdefault(ch, []).append(w)
    for lst in idx.values():
        lst.sort(key=lambda w: (len(w), w))
    return idx


def _pinyin_hints(ch: str, mmah_dict: Dict[str, Any], u: Unihan) -> List[str]:
    py = list((mmah_dict.get(ch) or {}).get("pinyin") or [])
    if not py:
        py = list(u.mandarin.get(ch, []))
    if not py and ch in K.RADICAL_EQUIV:
        eq = K.RADICAL_EQUIV[ch]
        py = list((mmah_dict.get(eq) or {}).get("pinyin") or u.mandarin.get(eq, []))
    return list(dict.fromkeys(py))


def _todo(en: Optional[str]) -> str:
    return "TODO: " + (en or "").strip()


# =============================================================== build

def build_master(
    data_dir: Path,
    ko_loc: Optional[Dict[str, Any]] = None,
    categories: Optional[List[str]] = None,
) -> Dict[str, Any]:
    ko_loc = ko_loc or {}
    categories = categories or list(K.CATEGORIES)
    ssot = load_ssot_hanzi(data_dir)
    graphics, mmah_dict = load_mmah(data_dir)
    u = load_unihan(unihan_dir(data_dir))
    freq = load_freq_sim(data_dir)
    char_words, _ = load_drkameleon(data_dir)
    cedict = load_cedict(data_dir)
    cedict_chars = _cedict_char_index(cedict)

    cats = classify(ssot, graphics, u)
    ssot_by_char = {s["char"]: s for s in ssot}
    cat_of = {c: k for k, lst in cats.items() for c in lst}

    def sort_key_simp(c: str):
        return (0 if cat_of.get(c) == "hsk" else 1, freq.get(c, INF), ord(c))

    in_simp_dataset = lambda c: cat_of.get(c) in ("hsk", "ext_simp")  # noqa: E731

    ext_sorted = sorted(cats["ext_simp"], key=lambda c: (freq.get(c, INF), ord(c)))
    ids: Dict[str, int] = {}
    for c in cats["hsk"] + ext_sorted:
        ids[c] = len(ids) + 1
    resolved = {t: resolve_simplified_ref(t, u, cedict.t2s, in_simp_dataset, sort_key_simp,
                                         cedict.compound_t2s.get(t)) for t in cats["traditional_only"]}
    trad_sorted = sorted(
        cats["traditional_only"],
        key=lambda t: (min([ids[r] for r in resolved[t]["simplified_ref"] if r in ids] or [INF]), ord(t)),
    )
    for c in trad_sorted:
        ids[c] = len(ids) + 1
    order = cats["hsk"] + ext_sorted + trad_sorted

    dropped_self = 0
    records: List[Dict[str, Any]] = []
    hints: Dict[str, Any] = {}
    for ch in order:
        cat = cat_of[ch]
        if cat not in categories:
            continue
        gfx = graphics[ch]
        d_info = mmah_dict.get(ch, {})
        strokes = [normalize_svg_path_y(p) for p in gfx["strokes"]]
        medians, vectors = normalize_medians(gfx["medians"])
        loc = ko_loc.get(ch, {})
        py_hints = _pinyin_hints(ch, mmah_dict, u)
        def_en = d_info.get("definition") or u.definition.get(ch) or ""

        # ---- readings
        if loc.get("readings"):
            readings = [dict(r, pos=K.normalize_pos(r.get("pos"))) for r in loc["readings"]]
            readings = [{
                "pinyin": r["pinyin"], "pinyin_numeric": r["pinyin_numeric"],
                "modern_meanings_ko": r["modern_meanings_ko"], "pos": r["pos"],
                "usage_note_ko": r.get("usage_note_ko"),
            } for r in readings]
        else:
            readings = [{
                "pinyin": py, "pinyin_numeric": marks_to_numeric(py),
                "modern_meanings_ko": [_todo(def_en)], "pos": [], "usage_note_ko": None,
            } for py in (py_hints or [""])]

        # ---- example hints
        if cat == "traditional_only":
            ex_words = [w for w in cedict.by_trad_char.get(ch, []) if ch not in w]
            ex_words = sorted(dict.fromkeys(ex_words), key=lambda w: (len(w), w))[:6]
            ex_hint = []
            for w in ex_words:
                e = cedict.by_simp[w]
                defs = cedict_definitions(e)
                ex_hint.append({"word": w, "trad_word": e.get("traditional") or w,
                                "pinyin": defs[0]["pinyin"] if defs else "",
                                "meaning_en": defs[0]["definition_en"] if defs else ""})
            ex_source = "cedict" if ex_hint else "none"
        else:
            dk = [w for w in char_words.get(ch, []) if len(w["word"]) >= 2][:6]
            if dk:
                ex_hint = [{"word": w["word"], "trad_word": w["trad_word"], "pinyin": w["pinyin"],
                            "meaning_en": "; ".join(w["meanings_en"][:2])} for w in dk]
                ex_source = "drkameleon"
            else:
                ex_hint = []
                for w in cedict_chars.get(ch, [])[:6]:
                    e = cedict.by_simp[w]
                    defs = cedict_definitions(e)
                    ex_hint.append({"word": w, "trad_word": e.get("traditional") or w,
                                    "pinyin": defs[0]["pinyin"] if defs else "",
                                    "meaning_en": defs[0]["definition_en"] if defs else ""})
                ex_source = "cedict" if ex_hint else "none"
        if loc.get("examples"):
            examples = loc["examples"]
        else:
            examples = [{"word": h["word"], "trad_word": h["trad_word"], "pinyin": h["pinyin"],
                         "meaning_ko": _todo(h["meaning_en"])} for h in ex_hint[:3]]

        # ---- traditional variants
        tv_out: List[Dict[str, Any]] = []
        if cat != "traditional_only":
            kept = traditional_variants_for(ch, u.ktrad)
            loc_tv = loc.get("traditional_variants", {}) or {}
            dropped_self += sum(1 for t in loc_tv if t not in kept)
            for t in kept:
                tl = loc_tv.get(t, {})
                tv_out.append({
                    "trad": t,
                    "is_same_as_simplified": t == ch,
                    "unihan_khangul": list(u.khangul.get(t, [])),
                    "hun_eum_ko": tl.get("hun_eum_ko") or _todo("/".join(u.khangul.get(t, []))),
                    "distinction_note_ko": tl.get("distinction_note_ko"),
                })

        ss = ssot_by_char.get(ch)
        rec: Dict[str, Any] = {
            "id": ids[ch],
            "char": ch,
            "codepoint": f"U+{ord(ch):04X}",
            "category": cat,
            "hsk_level": ss["hsk_level"] if ss else None,
            "hsk_band": ss["hsk_band"] if ss else None,
            "is_handwritten": bool(ss and ss["is_handwritten"]),
            "frequency_rank": freq.get(ch),
            "radical": d_info.get("radical") or ch,
            "stroke_count": len(strokes),
            "is_polyphone": len(readings) > 1,
            "readings": readings,
            "traditional_variants": tv_out,
            "examples": examples,
        }
        if cat == "traditional_only":
            r = resolved[ch]
            rec.update({
                "simplified_ref": r["simplified_ref"],
                "simplified_ref_resolved": r["simplified_ref_resolved"],
                "unihan_simplified_variant": list(u.ksimp.get(ch, [])),
                "unihan_khangul": list(u.khangul.get(ch, [])),
                "hun_eum_ko": loc.get("hun_eum_ko") or _todo("/".join(u.khangul.get(ch, []))),
                "distinction_note_ko": loc.get("distinction_note_ko") or _todo(def_en),
                "sibling_traditionals": r["sibling_traditionals"],
            })
            one_to_n = len(r["sibling_traditionals"]) > 0
        else:
            one_to_n = len(tv_out) > 1
        rec["geometry"] = {"viewBox": K.VIEWBOX, "strokes": strokes, "medians": medians, "stroke_vectors": vectors}
        rec["qa_flags"] = {
            "has_1_to_n_traditional": one_to_n,
            "has_meaning_divergence_ko_zh": bool(loc.get("has_meaning_divergence_ko_zh", False)),
            "svg_missing": False,
            "verified_human": bool(loc.get("verified_human", False)),
            "is_radical_form": ch in K.RADICAL_EQUIV,
        }
        records.append(rec)
        hints[ch] = {
            "pinyin_hint": py_hints,
            "unihan_mandarin": " ".join(u.mandarin.get(ch, [])) or None,
            "unihan_definition_en": u.definition.get(ch),
            "mmah_definition_en": d_info.get("definition"),
            "radical_equivalent": K.RADICAL_EQUIV.get(ch),
            "examples_hint": ex_hint,
            "examples_source": ex_source,
            "cedict_hint": cedict_definitions(cedict.by_simp[ch]) if ch in cedict.by_simp else [],
        }

    summary = summarize(records, dropped_self)
    return {
        "meta": {
            "schema_version": K.SCHEMA_VERSION,
            "ssot_source": K.SSOT_SOURCE,
            "hsk_standard": K.HSK_STANDARD,
            "coordinate_system": K.COORDINATE_SYSTEM,
            "sources": {"hsk30_commit": K.HSK30_COMMIT, "unihan_version": u.version or K.UNIHAN_VERSION},
            "category_counts": {k: len(v) for k, v in cats.items()},
            "summary": summary,
        },
        "characters": records,
        "hints": hints,
    }


def is_complete(rec: Dict[str, Any]) -> bool:
    if "TODO" in dumps(rec):
        return False
    if not rec["examples"]:
        return False
    if rec["category"] == "traditional_only":
        for k in ("simplified_ref", "hun_eum_ko", "distinction_note_ko", "sibling_traditionals"):
            if k not in rec or rec[k] in (None, "") or (k == "simplified_ref" and not rec[k]):
                return False
    return True


def summarize(records: List[Dict[str, Any]], dropped_self: int) -> Dict[str, Any]:
    out: Dict[str, Any] = {"categories": {}, "dropped_self_variant_loc": dropped_self}
    for cat in K.CATEGORIES:
        rs = [r for r in records if r["category"] == cat]
        out["categories"][cat] = {
            "total": len(rs),
            "localized": sum(1 for r in rs if is_complete(r)),
            "one_to_n": sum(1 for r in rs if r["qa_flags"]["has_1_to_n_traditional"]),
        }
    out["one_to_n_hsk_1_6"] = sum(
        1 for r in records if r["category"] == "hsk" and (r["hsk_level"] or 9) <= 6 and r["qa_flags"]["has_1_to_n_traditional"]
    )
    out["simplified_ref_unresolved"] = sum(
        1 for r in records if r["category"] == "traditional_only" and not r["simplified_ref_resolved"]
    )
    if records:
        out["id_range"] = [records[0]["id"], records[-1]["id"]]
    return out


def print_summary(master: Dict[str, Any], out: Path) -> None:
    s = master["meta"]["summary"]
    print("=== ETL build summary ===")
    for cat, v in s["categories"].items():
        print(f"  {cat:17s} localized {v['localized']:5d}/{v['total']:5d}   1:N {v['one_to_n']}")
    print(f"  1:N HSK 1-6: {s['one_to_n_hsk_1_6']}   dropped self-variant loc entries: {s['dropped_self_variant_loc']}")
    print(f"  simplified_ref unresolved (traditional_only): {s['simplified_ref_unresolved']}")
    if "id_range" in s:
        print(f"  global id range: {s['id_range'][0]}..{s['id_range'][1]}")
    size = out.stat().st_size if out.exists() else 0
    print(f"  output: {out} ({size:,} bytes)")


def cmd_build(args) -> int:
    try:
        ko = load_ko_localizations(args.ko_loc)
        master = build_master(args.data_dir, ko, args.categories)
    except (SourceError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    cc = master["meta"]["category_counts"]
    expected = K.CATEGORY_COUNTS
    if cc != expected:
        print(f"ERROR: category counts {cc} != expected {expected}", file=sys.stderr)
        return 2
    write_json_atomic(args.out, master)
    print_summary(master, args.out)
    return 0


# =============================================================== export-batches

def _items_for_set(master: Dict[str, Any], set_name: str) -> List[Dict[str, Any]]:
    cat = BATCH_SETS[set_name]
    rs = [r for r in master["characters"] if r["category"] == cat]
    if set_name == "level7_9":
        rs = [r for r in rs if r["hsk_band"] == "7-9"]
    return sorted(rs, key=lambda r: r["id"])


def make_batch_item(rec: Dict[str, Any], master: Dict[str, Any], by_char: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    h = master["hints"][rec["char"]]
    item = {
        "id": rec["id"], "char": rec["char"], "category": rec["category"], "hsk_band": rec["hsk_band"],
        "pinyin_hint": h["pinyin_hint"], "unihan_mandarin": h["unihan_mandarin"],
        "unihan_definition_en": h["unihan_definition_en"], "mmah_definition_en": h["mmah_definition_en"],
        "radical_equivalent": h["radical_equivalent"],
        "unihan_khangul": rec.get("unihan_khangul")
        if rec["category"] == "traditional_only" else next((t["unihan_khangul"] for t in rec["traditional_variants"] if t["is_same_as_simplified"]), []),
        "traditional_candidates": [{"trad": t["trad"], "unihan_khangul": t["unihan_khangul"]} for t in rec["traditional_variants"]],
        "examples_hint": h["examples_hint"], "examples_source": h["examples_source"], "cedict_hint": h["cedict_hint"],
    }
    if rec["category"] == "traditional_only":
        inherited = []
        for s in rec["simplified_ref"]:
            r = by_char.get(s)
            if r and r["category"] != "traditional_only" and is_complete(r):
                inherited.append({"char": s, "readings": r["readings"], "examples": r["examples"]})
        item.update({"simplified_ref": rec["simplified_ref"], "sibling_traditionals": rec["sibling_traditionals"],
                     "inherited": inherited})
    return item


def cmd_export_batches(args) -> int:
    master = read_json(args.master)
    by_char = {r["char"]: r for r in master["characters"]}
    recs = _items_for_set(master, args.set)
    if args.set == "trad_only":
        bad = [r["char"] for r in recs if r["simplified_ref"] and r["simplified_ref"][0] in by_char
               and not is_complete(by_char[r["simplified_ref"][0]])]
        if bad:
            print(f"ERROR: {len(bad)} traditional_only items have an unlocalized simplified_ref[0]: {''.join(bad[:30])}")
            return 1
    items = [make_batch_item(r, master, by_char) for r in recs]
    bs = args.batch_size
    total = (len(items) + bs - 1) // bs
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    conflicts = 0
    for n in range(total):
        payload = {"batch_set": args.set, "batch_no": n + 1, "batch_total": total, "schema": "loc_hanzi_v2",
                   "instructions_ref": "docs/LOCALIZATION_GUIDE.md", "items": items[n * bs:(n + 1) * bs]}
        p = out_dir / f"in_{n + 1:03d}.json"
        text = dumps(payload, minify=False) + "\n"
        if p.exists() and p.read_text(encoding="utf-8") != text and not args.force:
            print(f"ERROR: {p} exists and differs (use --force to overwrite)")
            conflicts += 1
            continue
        p.write_text(text, encoding="utf-8")
    if conflicts:
        return 1
    manifest = {"set": args.set, "batch_size": bs, "batch_total": total, "item_count": len(items),
                "items_sha256": hashlib.sha256(dumps(items).encode("utf-8")).hexdigest()}
    write_json_atomic(out_dir / "manifest.json", manifest, minify=False)
    print(f"Exported {total} batches ({len(items)} items) to {out_dir}")
    return 0


# =============================================================== split

def chunk_payload(plan: Dict[str, Any], recs: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "meta": {
            "schema_version": K.SCHEMA_VERSION, "ssot_source": K.SSOT_SOURCE, "hsk_standard": K.HSK_STANDARD,
            "coordinate_system": K.COORDINATE_SYSTEM, "chunk_key": plan["key"], "category": plan["category"],
            "hsk_level": plan["hsk_level"], "hsk_band": plan["hsk_band"], "part": plan["part"], "parts": plan["parts"],
            "total_characters": len(recs), "id_first": recs[0]["id"], "id_last": recs[-1]["id"],
        },
        "characters": recs,
    }


def cmd_split(args) -> int:
    master = read_json(args.master)
    by_id = {r["id"]: r for r in master["characters"]}
    written, skipped, errors = [], [], 0
    for plan in K.CHUNK_PLAN:
        recs = [by_id[i] for i in range(plan["id_first"], plan["id_last"] + 1) if i in by_id]
        if len(recs) != plan["count"]:
            skipped.append((plan["key"], f"{len(recs)}/{plan['count']} records present"))
            continue
        incomplete = [r["char"] for r in recs if not is_complete(r)]
        if incomplete:
            skipped.append((plan["key"], f"{len(incomplete)} incomplete records"))
            continue
        bad_cat = [r["char"] for r in recs if r["category"] != plan["category"]]
        if bad_cat:
            print(f"ERROR: chunk {plan['key']} contains wrong-category records: {''.join(bad_cat[:20])}")
            errors += 1
            continue
        payload = chunk_payload(plan, recs)
        data = dumps(payload).encode("utf-8")
        if len(data) > args.max_chunk_bytes:
            print(f"ERROR: chunk {plan['key']} is {len(data):,} bytes > limit {args.max_chunk_bytes:,}")
            errors += 1
            continue
        n = write_json_atomic(args.pwa_dir / plan["file"], payload)
        written.append((plan["key"], plan["file"], n))
    for key, file, n in written:
        print(f"  wrote {key:12s} {file} ({n:,} bytes)")
    for key, why in skipped:
        print(f"  WARN skipped {key}: {why}")
    print(f"Split: {len(written)} chunks written, {len(skipped)} skipped, {errors} errors")
    if errors:
        return 1
    if args.require_complete and skipped:
        print("ERROR: --require-complete and some chunks are incomplete")
        return 1
    return 0


# =============================================================== CLI

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--data-dir", type=Path, default=Path("raw_data"))
    b.add_argument("--out", type=Path, default=Path("dist/master_all.json"))
    b.add_argument("--ko-loc", type=Path, nargs="*", default=None)
    b.add_argument("--categories", nargs="+", choices=K.CATEGORIES, default=None)
    e = sub.add_parser("export-batches")
    e.add_argument("--master", type=Path, default=Path("dist/master_all.json"))
    e.add_argument("--set", required=True, choices=sorted(BATCH_SETS))
    e.add_argument("--out-dir", type=Path, required=True)
    e.add_argument("--batch-size", type=int, default=50)
    e.add_argument("--force", action="store_true")
    s = sub.add_parser("split")
    s.add_argument("--master", type=Path, default=Path("dist/master_all.json"))
    s.add_argument("--pwa-dir", type=Path, default=Path("pwa"))
    s.add_argument("--require-complete", action="store_true")
    s.add_argument("--max-chunk-bytes", type=int, default=K.CHUNK_MAX_BYTES)
    args = ap.parse_args(argv)
    return {"build": cmd_build, "export-batches": cmd_export_batches, "split": cmd_split}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
