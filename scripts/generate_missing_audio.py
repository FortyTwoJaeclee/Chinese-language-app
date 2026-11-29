#!/usr/bin/env python3
"""Build ``pwa/audio``: native copies + edge-tts for the rest, then ``audio/index.json`` (§3.8).

    --pwa-dir pwa --data-dir raw_data [--keys-from {raw,pwa}] [--no-copy-native] [--no-tts]
    [--only-keys K...] [--concurrency 8] [--retries 4] [--voice zh-CN-XiaoxiaoNeural]
    [--rate=-10%] [--dry-run] [--prune-orphans] [--report dist/audio_report.json]

Steps: keys → native copy (DENY_NATIVE glyphs that are byte-identical to the upstream
recording are deleted and regenerated) → TTS (``*.part`` + ``os.replace``, exponential
backoff, homophone substitution as a last resort) → duplicate-hash audit → index → report.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.io import read_json, write_json_atomic  # noqa: E402
from lib.keys import (  # noqa: E402
    audio_filename, audio_keys_from_pwa, audio_keys_from_raw, hanzi_chunk_files, is_valid_key, primary_pinyin,
    sense_key_base,
)
from lib.sources import audio_dir as upstream_audio_dir, load_freq_sim  # noqa: E402

MIN = K.AUDIO_MIN_BYTES


def _ok(p: Path) -> bool:
    return p.exists() and p.stat().st_size >= MIN


def _md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def generated_at() -> str:
    sde = os.environ.get("SOURCE_DATE_EPOCH")
    dt = datetime.fromtimestamp(int(sde), timezone.utc) if sde else datetime.now(timezone.utc)
    return dt.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ native copy

def native_source(key: str, upstream: Path) -> Path:
    base, _ = sense_key_base(key)
    return upstream / audio_filename(base)


def copy_native(keys: List[str], out_dir: Path, upstream: Path, dry_run: bool = False) -> Dict[str, List[str]]:
    copied, denied_deleted = [], []
    for key in keys:
        dest = out_dir / audio_filename(key)
        src = native_source(key, upstream)
        if key in K.DENY_NATIVE:
            # A deny-listed glyph that still holds the upstream recording is wrong (bug 2): delete → TTS.
            if dest.exists() and _ok(src) and dest.read_bytes() == src.read_bytes():
                denied_deleted.append(key)
                if not dry_run:
                    dest.unlink()
            continue
        if _ok(dest) or not _ok(src):
            continue
        copied.append(key)
        if not dry_run:
            tmp = dest.with_name(dest.name + ".part")
            shutil.copyfile(src, tmp)
            os.replace(tmp, dest)
    return {"copied": copied, "deny_deleted": denied_deleted}


# ------------------------------------------------------------------ TTS

def tts_text(key: str) -> str:
    base, _ = sense_key_base(key)
    return K.RADICAL_EQUIV.get(base, base)


async def synth(text: str, dest: Path, voice: str, rate: str, retries: int, sem: asyncio.Semaphore,
                base_delay: float = 0.6) -> bool:
    """Synthesize ``text`` into ``dest`` atomically. Returns True on a ≥ MIN-byte file."""
    import edge_tts  # lazy: only needed when TTS actually runs

    part = dest.with_name(dest.name + ".part")
    async with sem:
        for attempt in range(1, retries + 1):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate)
                await comm.save(str(part))
                if part.exists() and part.stat().st_size >= MIN:
                    os.replace(part, dest)
                    return True
            except Exception as exc:  # network / service errors → retry
                print(f"    TTS attempt {attempt}/{retries} failed for {text!r}: {exc}")
            if part.exists():
                part.unlink()
            if attempt < retries:
                await asyncio.sleep(base_delay * (2 ** (attempt - 1)))
    return False


def homophone_substitute(key: str, pinyin_map: Dict[str, str], freq: Dict[str, int]) -> Optional[str]:
    target = primary_pinyin(key, pinyin_map)
    if not target:
        return None
    cands = [c for c, py in pinyin_map.items()
             if c != key and len(c) == 1 and py == target and c in freq and c not in K.DENY_NATIVE]
    if not cands:
        return None
    return min(cands, key=lambda c: (freq[c], ord(c)))


async def run_tts(keys: List[str], out_dir: Path, args, pinyin_map: Dict[str, str], freq: Dict[str, int]
                  ) -> Tuple[List[str], Dict[str, str], List[str]]:
    sem = asyncio.Semaphore(args.concurrency)
    todo = [k for k in keys if not _ok(out_dir / audio_filename(k))]
    done: List[str] = []
    subst: Dict[str, str] = {}
    failed: List[str] = []

    async def one(k: str):
        dest = out_dir / audio_filename(k)
        if await synth(tts_text(k), dest, args.voice, args.rate, args.retries, sem):
            done.append(k)
            return
        alt = homophone_substitute(k, pinyin_map, freq)
        if alt and await synth(alt, dest, args.voice, args.rate, args.retries, sem):
            subst[k] = alt
            return
        failed.append(k)

    if todo:
        print(f"  TTS: {len(todo)} keys to synthesize")
        await asyncio.gather(*(one(k) for k in todo))
    return done, subst, failed


# ------------------------------------------------------------------ index / audit

def classify(key: str, out_dir: Path, upstream: Path, prev: Dict[str, str], subst: Dict[str, str]) -> str:
    if key in subst:
        return "s"
    dest = out_dir / audio_filename(key)
    src = native_source(key, upstream)
    base, _ = sense_key_base(key)
    if (key not in K.DENY_NATIVE) and _ok(src) and dest.stat().st_size == src.stat().st_size \
            and dest.read_bytes() == src.read_bytes():
        return "n"
    if base in K.RADICAL_EQUIV:
        return "s"
    if prev.get(key) == "s":
        return "s"
    return "t"


def duplicate_audit(items: List[str], out_dir: Path, pinyin_map: Dict[str, str]) -> Tuple[List[List[str]], List[List[str]]]:
    """Return (allowed groups, violating groups) of keys whose MP3s are byte-identical."""
    groups: Dict[str, List[str]] = {}
    for k in items:
        p = out_dir / audio_filename(k)
        if p.exists():
            groups.setdefault(_md5(p), []).append(k)
    allowed, bad = [], []
    for ks in groups.values():
        if len(ks) < 2:
            continue
        pys = {primary_pinyin(k, pinyin_map) for k in ks}
        (allowed if len(pys) == 1 and "" not in pys else bad).append(sorted(ks))
    return allowed, bad


def load_prev_index(path: Path) -> Dict[str, str]:
    try:
        data = read_json(path)
    except Exception:
        return {}
    if isinstance(data, dict) and isinstance(data.get("items"), dict):
        return data["items"]
    return {}


def build_index(keys: List[str], out_dir: Path, upstream: Path, prev: Dict[str, str], subst: Dict[str, str],
                voice: str) -> Tuple[Dict[str, Any], List[str]]:
    items: Dict[str, str] = {}
    missing: List[str] = []
    total = 0
    for k in sorted(keys):
        p = out_dir / audio_filename(k)
        if not _ok(p):
            missing.append(k)
            continue
        items[k] = classify(k, out_dir, upstream, prev, subst)
        total += p.stat().st_size
    idx = {
        "schema_version": 2, "generated_at": generated_at(), "voice_tts": voice, "count": len(items),
        "native": sum(1 for v in items.values() if v == "n"),
        "tts": sum(1 for v in items.values() if v != "n"),
        "total_bytes": total, "items": items,
    }
    return idx, missing


def polyphone_keys(pwa_dir: Path) -> List[str]:
    out = []
    for p in hanzi_chunk_files(pwa_dir):
        for c in read_json(p).get("characters", []):
            if c.get("is_polyphone"):
                out.append(c["char"])
    return out


# ------------------------------------------------------------------ main

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pwa-dir", type=Path, default=Path("pwa"))
    ap.add_argument("--data-dir", type=Path, default=Path("raw_data"))
    ap.add_argument("--keys-from", choices=["raw", "pwa"], default="pwa")
    ap.add_argument("--no-copy-native", action="store_true")
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--only-keys", nargs="+", default=None)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--retries", type=int, default=4)
    ap.add_argument("--voice", default=K.TTS_VOICE)
    ap.add_argument("--rate", default="-10%")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prune-orphans", action="store_true")
    ap.add_argument("--report", type=Path, default=Path("dist/audio_report.json"))
    args = ap.parse_args(argv)

    out_dir: Path = args.pwa_dir / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    upstream = upstream_audio_dir(args.data_dir)

    # 1. keys
    if args.keys_from == "raw":
        keys, pinyin_map = audio_keys_from_raw(args.data_dir)
    else:
        keys, pinyin_map = audio_keys_from_pwa(args.pwa_dir)
    bad_keys = [k for k in keys if not is_valid_key(k)]
    if bad_keys:
        print(f"ERROR: {len(bad_keys)} keys violate the key grammar: {bad_keys[:10]}")
        return 1
    work = keys
    if args.only_keys:
        only = set(args.only_keys)
        unknown = only - set(keys)
        if unknown:
            print(f"  WARN --only-keys not in the required key set: {sorted(unknown)}")
        work = [k for k in keys if k in only] + sorted(unknown)
    print(f"Audio keys ({args.keys_from}): {len(keys)} required, {len(work)} to process")

    # 2. native copy
    native = {"copied": [], "deny_deleted": []}
    if not args.no_copy_native:
        native = copy_native(work, out_dir, upstream, args.dry_run)
        print(f"  native copies: {len(native['copied'])}; deny-list files reset: {native['deny_deleted']}")

    # 3. TTS
    tts_done: List[str] = []
    subst: Dict[str, str] = {}
    failed: List[str] = []
    if not args.no_tts and not args.dry_run:
        freq = load_freq_sim(args.data_dir)
        tts_done, subst, failed = asyncio.run(run_tts(work, out_dir, args, pinyin_map, freq))
        print(f"  TTS generated: {len(tts_done)}; substituted: {subst}; failed: {failed}")
    elif args.dry_run:
        pending = [k for k in work if not _ok(out_dir / audio_filename(k))]
        print(f"  dry-run: {len(pending)} keys would need TTS")

    # 5. index (built over all required keys)
    prev = load_prev_index(out_dir / "index.json")
    idx, missing = build_index(keys, out_dir, upstream, prev, subst, args.voice)

    # 4. duplicate-hash audit
    allowed, bad = duplicate_audit(list(idx["items"]), out_dir, pinyin_map)

    on_disk = {p.name for p in out_dir.glob("cmn-*.mp3")}
    expected = {audio_filename(k) for k in keys}
    orphans = sorted(on_disk - expected)
    if orphans:
        print(f"  WARN {len(orphans)} orphan MP3 files (not in key set)")
        if args.prune_orphans and not args.dry_run:
            for name in orphans:
                (out_dir / name).unlink()
            print(f"  pruned {len(orphans)} orphans")

    if not args.dry_run:
        write_json_atomic(out_dir / "index.json", idx)
    report = {
        "generated_at": idx["generated_at"], "keys_from": args.keys_from, "required": len(keys),
        "processed": len(work), "native_copied": native["copied"], "deny_native_reset": native["deny_deleted"],
        "tts_generated": tts_done, "homophone_substitutions": subst, "tts_failed": failed,
        "missing": missing, "orphans": orphans, "duplicate_groups_allowed": allowed,
        "duplicate_groups_violating": bad,
        "tts_polyphones_for_manual_qa": sorted(
            [k for k in polyphone_keys(args.pwa_dir) if idx["items"].get(k) in ("t", "s")],
            key=lambda k: (k not in K.DENY_NATIVE, k)),
        "index": {k: idx[k] for k in ("count", "native", "tts", "total_bytes")},
    }
    if not args.dry_run:
        write_json_atomic(args.report, report, minify=False)
    print(f"Index: count={idx['count']} native={idx['native']} tts={idx['tts']} "
          f"total={idx['total_bytes'] / 1048576:.2f} MB")
    print(f"Duplicate-hash groups: allowed={allowed} violating={bad}")
    rc = 0
    if missing and not args.dry_run:
        print(f"ERROR: {len(missing)} required keys have no audio: {missing[:20]}")
        rc = 1
    if bad:
        print("ERROR: duplicate-hash audit failed (identical audio for keys with different primary pinyin)")
        rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
