#!/usr/bin/env python3
"""Fetch the pinned upstream datasets into ``raw_data/`` and verify them against ``scripts/sources.lock.json``.

    python3 scripts/fetch_sources.py [--data-dir raw_data]   # fetch everything, then verify the lock
    python3 scripts/fetch_sources.py --update-lock           # fetch only what is missing, then rewrite the lock
    python3 scripts/fetch_sources.py --verify-only           # no network; exit 1 on any mismatch

Sources:
  1. krmanik/HSK-3.0 pinned to commit 6d52713b… (SSOT: New HSK 2025)
  2. drkameleon/complete-hsk-vocabulary complete.json (examples / frequency only)
  3. skishore/makemeahanzi graphics.txt + dictionary.txt
  4. Unicode Unihan 18.0.0 (Unihan_Readings.txt, Unihan_Variants.txt)

The lock records the SHA-256 of every consumed data file. The ~10,900 upstream MP3s in
``New HSK (2025)/Audio`` are recorded as one manifest digest (sha256 over sorted
``name<TAB>sha256`` lines) plus a file count, to keep the lock small.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.constants import HSK30_COMMIT, SSOT_DIRNAME, UNIHAN_URL, UNIHAN_VERSION  # noqa: E402
from lib.io import sha256_file  # noqa: E402

LOCK_PATH = Path(__file__).resolve().parent / "sources.lock.json"
HSK_REPO = "https://github.com/krmanik/HSK-3.0.git"
DRK_URL = "https://raw.githubusercontent.com/drkameleon/complete-hsk-vocabulary/main/complete.json"
MMAH_BASE = "https://raw.githubusercontent.com/skishore/makemeahanzi/master/"
AUDIO_REL = f"HSK-3.0/{SSOT_DIRNAME}/Audio"

SSOT_SUBDIRS = ("HSK Hanzi", "HSK Handwritten", "HSK Words", "HSK Words/temp", "Anki xiehanzi")


def tracked_files(data_dir: Path) -> List[str]:
    """Relative paths (POSIX) of every consumed data file, excluding the Audio directory."""
    rels: List[str] = []
    ssot = data_dir / "HSK-3.0" / SSOT_DIRNAME
    for sub in SSOT_SUBDIRS:
        for p in sorted((ssot / sub).glob("*.txt")):
            rels.append(p.relative_to(data_dir).as_posix())
    for rel in ("HSK-3.0/Scripts and data/freq_sim.txt", "HSK-3.0/Scripts and data/all_cedict.json",
                "drkameleon/complete.json", "makemeahanzi/graphics.txt", "makemeahanzi/dictionary.txt",
                "unihan/Unihan.zip", "unihan/Unihan_Readings.txt", "unihan/Unihan_Variants.txt"):
        rels.append(rel)
    return rels


def audio_manifest(data_dir: Path) -> Dict[str, object]:
    d = data_dir / AUDIO_REL
    lines = []
    files = sorted(d.glob("*.mp3")) if d.exists() else []
    for p in files:
        lines.append(f"{p.name}\t{sha256_file(p)}")
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return {"path": AUDIO_REL, "count": len(files), "manifest_sha256": digest}


def hsk_head(data_dir: Path) -> Optional[str]:
    repo = data_dir / "HSK-3.0"
    if not (repo / ".git").exists():
        return None
    out = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


# ------------------------------------------------------------------ fetch

def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[GET] {url} -> {dest}")
    tmp = dest.with_name(dest.name + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)
    print(f"      OK ({dest.stat().st_size:,} bytes)")


def fetch_hsk(data_dir: Path) -> None:
    repo = data_dir / "HSK-3.0"
    if hsk_head(data_dir) == HSK30_COMMIT:
        print(f"[GIT] HSK-3.0 already at {HSK30_COMMIT[:12]}")
        return
    repo.mkdir(parents=True, exist_ok=True)
    run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True)  # noqa: E731
    if not (repo / ".git").exists():
        run("init", "-q")
        run("remote", "add", "origin", HSK_REPO)
    print(f"[GIT] fetching {HSK_REPO} @ {HSK30_COMMIT}")
    run("fetch", "--depth", "1", "origin", HSK30_COMMIT)
    run("checkout", "-q", "--force", HSK30_COMMIT)


def fetch_all(data_dir: Path, only_missing: bool) -> None:
    def need(p: Path) -> bool:
        return not only_missing or not p.exists()

    if not only_missing or hsk_head(data_dir) != HSK30_COMMIT:
        fetch_hsk(data_dir)
    if need(data_dir / "drkameleon/complete.json"):
        download(DRK_URL, data_dir / "drkameleon/complete.json")
    for name in ("graphics.txt", "dictionary.txt"):
        if need(data_dir / "makemeahanzi" / name):
            download(MMAH_BASE + name, data_dir / "makemeahanzi" / name)
    uz = data_dir / "unihan/Unihan.zip"
    if need(uz):
        download(UNIHAN_URL, uz)
    for name in ("Unihan_Readings.txt", "Unihan_Variants.txt"):
        if need(data_dir / "unihan" / name):
            with zipfile.ZipFile(uz) as zf:
                zf.extract(name, data_dir / "unihan")
            print(f"[ZIP] extracted unihan/{name}")


# ------------------------------------------------------------------ lock

def compute_lock(data_dir: Path) -> Dict[str, object]:
    files = {}
    for rel in tracked_files(data_dir):
        p = data_dir / rel
        if not p.exists():
            raise SystemExit(f"ERROR: missing source file {p}")
        files[rel] = sha256_file(p)
    return {
        "hsk30": {"repo": HSK_REPO, "commit": HSK30_COMMIT},
        "unihan": {"url": UNIHAN_URL, "version": UNIHAN_VERSION},
        "drkameleon": {"url": DRK_URL},
        "makemeahanzi": {"url": MMAH_BASE},
        "files": files,
        "audio": audio_manifest(data_dir),
    }


def verify_lock(data_dir: Path, lock_path: Path = LOCK_PATH) -> List[str]:
    if not lock_path.exists():
        return [f"lock file {lock_path} not found (run --update-lock)"]
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    errs = []
    head = hsk_head(data_dir)
    if head is not None and head != lock["hsk30"]["commit"]:
        errs.append(f"HSK-3.0 HEAD {head} != pinned {lock['hsk30']['commit']}")
    for rel, sha in lock["files"].items():
        p = data_dir / rel
        if not p.exists():
            errs.append(f"missing {rel}")
        elif sha256_file(p) != sha:
            errs.append(f"sha256 mismatch {rel}")
    extra = set(tracked_files(data_dir)) - set(lock["files"])
    for rel in sorted(extra):
        errs.append(f"untracked source file {rel} (run --update-lock)")
    am = audio_manifest(data_dir)
    la = lock.get("audio", {})
    if am["count"] != la.get("count") or am["manifest_sha256"] != la.get("manifest_sha256"):
        errs.append(f"audio manifest mismatch ({am['count']} files vs lock {la.get('count')})")
    return errs


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=Path("raw_data"))
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--update-lock", action="store_true")
    ap.add_argument("--lock", type=Path, default=LOCK_PATH)
    args = ap.parse_args(argv)

    if args.verify_only:
        errs = verify_lock(args.data_dir, args.lock)
        if errs:
            print(f"SOURCE VERIFICATION FAILED ({len(errs)} errors):")
            for e in errs[:50]:
                print(" -", e)
            return 1
        lock = json.loads(args.lock.read_text(encoding="utf-8"))
        print(f"SOURCE VERIFICATION PASSED: {len(lock['files'])} files + {lock['audio']['count']} audio files "
              f"match {args.lock.name} (HSK-3.0 @ {lock['hsk30']['commit'][:12]}, Unihan {lock['unihan']['version']})")
        return 0

    args.data_dir.mkdir(parents=True, exist_ok=True)
    fetch_all(args.data_dir, only_missing=args.update_lock)
    if hsk_head(args.data_dir) != HSK30_COMMIT:
        print(f"ERROR: HSK-3.0 is not at pinned commit {HSK30_COMMIT}")
        return 1
    if args.update_lock:
        lock = compute_lock(args.data_dir)
        args.lock.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {args.lock} ({len(lock['files'])} files, {lock['audio']['count']} audio files)")
        return 0
    errs = verify_lock(args.data_dir, args.lock)
    if errs:
        print(f"SOURCE VERIFICATION FAILED ({len(errs)} errors):")
        for e in errs[:50]:
            print(" -", e)
        return 1
    print("All upstream datasets fetched and verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
