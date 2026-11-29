#!/usr/bin/env python3
"""Verify the static PWA contract (§2.8) plus data/audio integrity (§3.10).

    python3 scripts/verify_pwa.py [PWA_DIR=pwa] [--expect-complete] [--skip-audio-hash]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import constants as K  # noqa: E402
from lib.io import read_json, sha12  # noqa: E402
from lib.keys import audio_filename, primary_pinyin  # noqa: E402
from lib.schema_check import schema_errors  # noqa: E402

CACHE_NAME_RE = re.compile(r"const CACHE_NAME = 'hsk30-hanzi-pwa-v6';")
ASSETS_RE = re.compile(r"const\s+ASSETS\s*=\s*\[(.*?)\];", re.S)
YFLIP_RE = re.compile(r"scale\(\s*1\s*,\s*-1\s*\)")
FORBIDDEN_JS = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function(",
                "setAttribute('style'", 'setAttribute("style"')
CSP_META_RE = re.compile(r"<meta\s+http-equiv=[\"']Content-Security-Policy[\"']\s+content=(?:\"([^\"]*)\"|'([^']*)')", re.I)
SCRIPT_TAG_RE = re.compile(r"<script\b([^>]*)>", re.I)
INLINE_HANDLER_RE = re.compile(r"\son[a-z]+\s*=", re.I)
BASE_ASSETS = {"./", "./index.html", "./manifest.json", "./icon-192.png", "./icon-512.png", "./data/catalog.json",
               "./data/hsk_level_1.json", "./audio/index.json"}
MAX_FILE = 100 * 1024 * 1024
MAX_TOTAL = 1024 * 1024 * 1024


def read_png_size(path: Path):
    header = path.read_bytes()[:24]
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a valid PNG")
    return struct.unpack(">II", header[16:24])


def check_static(pwa: Path, errs: List[str]) -> None:
    required = ["index.html", "manifest.json", "sw.js", "icon-192.png", "icon-512.png", "css/app.css", "js/app.js",
                "data/catalog.json", "audio/index.json"]
    for name in required:
        if not (pwa / name).exists():
            errs.append(f"MISSING: {name}")
    if not (pwa / "index.html").exists():
        return
    html = (pwa / "index.html").read_text(encoding="utf-8")
    if 'rel="manifest" href="./manifest.json"' not in html:
        errs.append('HTML: missing rel="manifest" href="./manifest.json"')
    csps = [a or b for a, b in CSP_META_RE.findall(html)]
    if len(csps) != 1:
        errs.append(f"HTML: expected exactly one CSP meta tag, found {len(csps)}")
    else:
        csp = csps[0]
        for need in ("default-src 'self'", "script-src 'self'", "object-src 'none'", "base-uri 'self'"):
            if need not in csp:
                errs.append(f"CSP: missing {need}")
        for bad in ("'unsafe-inline'", "'unsafe-eval'", "http:", "https:"):
            if bad in csp:
                errs.append(f"CSP: contains forbidden {bad}")
        if "*" in csp:
            errs.append("CSP: contains wildcard *")
    scripts = SCRIPT_TAG_RE.findall(html)
    for attrs in scripts:
        if "src=" not in attrs:
            errs.append("HTML: inline <script> without src")
    if not re.search(r"<script\s+type=[\"']module[\"']\s+src=[\"']\./js/app\.js[\"']", html):
        errs.append('HTML: entry point <script type="module" src="./js/app.js"> missing')
    if re.search(r"<style", html, re.I):
        errs.append("HTML: <style> element present")
    if re.search(r"\sstyle\s*=", html, re.I):
        errs.append("HTML: style= attribute present")
    if INLINE_HANDLER_RE.search(re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)):
        errs.append("HTML: inline on*= handler present")

    js_files = sorted((pwa / "js").glob("*.js")) if (pwa / "js").exists() else []
    for p in js_files + [pwa / "sw.js", pwa / "index.html"]:
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        for tok in FORBIDDEN_JS:
            if tok in text:
                errs.append(f"JS: {p.relative_to(pwa)} contains forbidden {tok}")
    if not any("serviceWorker.register('./sw.js'" in p.read_text(encoding="utf-8") for p in js_files):
        errs.append("JS: no file in js/ contains serviceWorker.register('./sw.js'")

    for p in list(pwa.rglob("*.html")) + list(pwa.rglob("*.js")) + list(pwa.rglob("*.css")):
        if YFLIP_RE.search(p.read_text(encoding="utf-8", errors="replace")):
            errs.append(f"YFLIP: runtime scale(1,-1) in {p.relative_to(pwa)}")

    if (pwa / "sw.js").exists():
        sw = (pwa / "sw.js").read_text(encoding="utf-8")
        if not CACHE_NAME_RE.search(sw):
            errs.append("SW: CACHE_NAME must be 'hsk30-hanzi-pwa-v6'")
        m = ASSETS_RE.search(sw)
        if not m:
            errs.append("SW: ASSETS array not found")
        else:
            assets = set(re.findall(r"['\"]([^'\"]+)['\"]", m.group(1)))
            expected = set(BASE_ASSETS)
            expected |= {"./css/" + p.name for p in sorted((pwa / "css").glob("*")) if p.is_file()} if (pwa / "css").exists() else set()
            expected |= {"./js/" + p.name for p in js_files}
            if assets != expected:
                errs.append(f"SW: ASSETS mismatch; missing {sorted(expected - assets)}, extra {sorted(assets - expected)}")
        for tok in ("206", "Content-Range"):
            if tok not in sw:
                errs.append(f"SW: must contain {tok}")

    if (pwa / "manifest.json").exists():
        man = read_json(pwa / "manifest.json")
        for key in ("id", "start_url", "scope"):
            if not str(man.get(key, "")).startswith("./"):
                errs.append(f"MANIFEST: {key} must start with ./")
        icons = man.get("icons") or []
        if not icons:
            errs.append("MANIFEST: icons empty")
        for ic in icons:
            f = pwa / ic.get("src", "").removeprefix("./")
            if not f.exists():
                errs.append(f"MANIFEST: icon missing {ic.get('src')}")
                continue
            w, h = read_png_size(f)
            if f"{w}x{h}" != ic.get("sizes"):
                errs.append(f"ICON: {f.name} is {w}x{h}, declared {ic.get('sizes')}")


def check_data(pwa: Path, errs: List[str], warns: List[str], expect_complete: bool, skip_hash: bool) -> None:
    cp = pwa / "data" / "catalog.json"
    if not cp.exists():
        return
    cat = read_json(cp)
    errs += schema_errors("catalog", cat)
    refs = [(c["file"], c["bytes"], c["sha256"]) for c in cat["chunks"] + cat["word_chunks"]]
    refs += [(v["file"], v["bytes"], v["sha256"]) for v in cat.get("search", {}).values()]
    if cat.get("audio"):
        refs.append((cat["audio"]["file"], cat["audio"]["bytes"], cat["audio"]["sha256"]))
    for f, b, s in refs:
        p = pwa / f
        if not p.exists():
            errs.append(f"CATALOG: missing {f}")
        elif p.stat().st_size != b or sha12(p) != s:
            errs.append(f"CATALOG: {f} bytes/sha mismatch")

    ap = pwa / "audio" / "index.json"
    if not ap.exists():
        return
    idx = read_json(ap)
    errs += schema_errors("audio_index", idx)
    items: Dict[str, str] = idx.get("items", {}) if isinstance(idx, dict) else {}
    needed: Dict[str, str] = {}
    for c in cat["chunks"]:
        for r in read_json(pwa / c["file"]).get("characters", []) if (pwa / c["file"]).exists() else []:
            needed[r["char"]] = r["readings"][0]["pinyin"]
    for c in cat["word_chunks"]:
        for w in read_json(pwa / c["file"]).get("words", []) if (pwa / c["file"]).exists() else []:
            needed.setdefault(w["audio_key"], w["pinyin"])
    for k in needed.keys() - items.keys():
        errs.append(f"AUDIO: {k} not in audio/index.json items")
    if expect_complete and items.keys() - needed.keys():
        errs.append(f"AUDIO: {len(items.keys() - needed.keys())} indexed keys have no learning entry")
    total_bytes = 0
    for k in items:
        p = pwa / "audio" / audio_filename(k)
        size = p.stat().st_size if p.is_file() else 0
        total_bytes += size
        if size < K.AUDIO_MIN_BYTES:
            errs.append(f"AUDIO: {audio_filename(k)} missing or < {K.AUDIO_MIN_BYTES} bytes")
    native = sum(value == "n" for value in items.values())
    for field, actual in (("count", len(items)), ("total_bytes", total_bytes),
                          ("native", native), ("tts", len(items) - native)):
        if idx.get(field) != actual:
            errs.append(f"AUDIO: index.{field}={idx.get(field)} differs from actual {actual}")
    on_disk = {p.name for p in (pwa / "audio").glob("cmn-*.mp3")}
    orphans = on_disk - {audio_filename(k) for k in items}
    if orphans:
        (errs if expect_complete else warns).append(f"AUDIO: {len(orphans)} orphan MP3 files")
    if not skip_hash:
        groups: Dict[str, List[str]] = {}
        for k in items:
            p = pwa / "audio" / audio_filename(k)
            if p.exists():
                groups.setdefault(hashlib.md5(p.read_bytes()).hexdigest(), []).append(k)
        for ks in groups.values():
            if len(ks) > 1:
                pys = {primary_pinyin(k, needed) for k in ks}
                if len(pys) != 1 or "" in pys:
                    errs.append(f"AUDIO: identical audio for keys with different primary pinyin: {sorted(ks)}")
    if expect_complete and idx.get("count") != K.EXPECTED_AUDIO_FILES:
        errs.append(f"AUDIO: count {idx.get('count')} != {K.EXPECTED_AUDIO_FILES}")


def check_sizes(pwa: Path, errs: List[str]) -> None:
    total = 0
    for p in pwa.rglob("*"):
        if p.is_file():
            n = p.stat().st_size
            total += n
            if n >= MAX_FILE:
                errs.append(f"SIZE: {p.relative_to(pwa)} is {n:,} bytes (>= 100 MB)")
    if total >= MAX_TOTAL:
        errs.append(f"SIZE: pwa/ totals {total:,} bytes (>= 1 GB)")


def verify_pwa(pwa: Path, expect_complete: bool = False, skip_audio_hash: bool = False):
    errs: List[str] = []
    warns: List[str] = []
    check_static(pwa, errs)
    check_data(pwa, errs, warns, expect_complete, skip_audio_hash)
    check_sizes(pwa, errs)
    return errs, warns


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pwa_dir", nargs="?", type=Path, default=Path("pwa"))
    ap.add_argument("--expect-complete", action="store_true")
    ap.add_argument("--skip-audio-hash", action="store_true")
    args = ap.parse_args(argv)
    errs, warns = verify_pwa(args.pwa_dir, args.expect_complete, args.skip_audio_hash)
    for w in warns:
        print(f"  WARN {w}")
    if errs:
        print(f"PWA VERIFICATION FAILED ({len(errs)} errors):")
        for e in errs[:100]:
            print(" -", e)
        return 1
    print(f"PWA VERIFICATION PASSED: {args.pwa_dir} (0 errors, {len(warns)} warnings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
