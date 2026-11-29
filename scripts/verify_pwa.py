#!/usr/bin/env python3
'''
Automated PWA Installability & Relative-Path Validator for GitHub Pages.
Verifies:
  1. All required files exist in pwa/ (index.html, manifest.json, sw.js, icons, sample JSON)
  2. manifest.json uses ./ relative paths and all referenced PNG icons exist with exact WxH
  3. sw.js ASSETS entries all exist on disk (0 404 risk during cache.addAll)
  4. index.html links ./manifest.json, registers ./sw.js, and uses 0 runtime Y-flips
'''

import json
import re
import struct
import sys
from pathlib import Path


def read_png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a valid PNG")
    return struct.unpack(">II", header[16:24])


def verify_pwa(pwa_dir: Path) -> list[str]:
    errors: list[str] = []

    required = [
        "index.html",
        "manifest.json",
        "sw.js",
        "icon-192.png",
        "icon-512.png",
        "audio/index.json",
        "data/hsk_level_1.json",
        "data/hsk_level_2.json",
        "data/hsk_level_3.json",
        "data/hsk_level_4.json",
        "data/hsk_level_5.json",
        "data/hsk_level_6.json",
    ]
    for name in required:
        if not (pwa_dir / name).exists():
            errors.append(f"MISSING: {pwa_dir / name}")

    if errors:
        return errors

    manifest = json.loads((pwa_dir / "manifest.json").read_text(encoding="utf-8"))
    for key in ("start_url", "scope"):
        val = manifest.get(key, "")
        if not val.startswith("./"):
            errors.append(f"MANIFEST: {key}='{val}' must use './' relative path for GitHub Pages subpath.")

    icons = manifest.get("icons", [])
    if not icons:
        errors.append("MANIFEST: icons array is empty.")
    for ic in icons:
        src = ic.get("src", "")
        if not src.startswith("./"):
            errors.append(f"MANIFEST: icon src '{src}' must use './' relative path.")
        icon_file = pwa_dir / src.lstrip("./")
        if not icon_file.exists():
            errors.append(f"MANIFEST: icon file missing -> {icon_file}")
        else:
            w, h = read_png_size(icon_file)
            if f"{w}x{h}" != ic.get("sizes"):
                errors.append(f"ICON: {icon_file.name} actual {w}x{h} != declared {ic.get('sizes')}")

    sw_text = (pwa_dir / "sw.js").read_text(encoding="utf-8")
    m = re.search(r"const\s+ASSETS\s*=\s*\[(.*?)\];", sw_text, re.S)
    if not m:
        errors.append("SW: ASSETS array not found in sw.js")
    else:
        assets = re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))
        for a in assets:
            if not a.startswith("./"):
                errors.append(f"SW: asset '{a}' must use './' relative path.")
            elif a != "./":
                target = pwa_dir / a.lstrip("./")
                if not target.exists():
                    errors.append(f"SW: cached asset does not exist (404 risk) -> {a}")

    html_text = (pwa_dir / "index.html").read_text(encoding="utf-8")
    if 'rel="manifest" href="./manifest.json"' not in html_text:
        errors.append("HTML: missing <link rel=\"manifest\" href=\"./manifest.json\">")
    if "serviceWorker.register('./sw.js'" not in html_text:
        errors.append("HTML: missing serviceWorker.register('./sw.js', ...)")
    if "scale(1, -1)" in html_text:
        errors.append("HTML: found forbidden runtime Y-flip scale(1, -1)")

    return errors


if __name__ == "__main__":
    target_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("./pwa")
    errs = verify_pwa(target_dir)
    if errs:
        print(f"PWA VERIFICATION FAILED ({len(errs)} errors):")
        for e in errs:
            print(" -", e)
        sys.exit(1)
    print(f"PWA VERIFICATION PASSED: {target_dir} (0 errors)")
