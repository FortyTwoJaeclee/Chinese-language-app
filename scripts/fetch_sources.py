#!/usr/bin/env python3
'''
Download all 4 upstream open-source datasets into ./raw_data/ with SHA-256 logging:
  1. krmanik/HSK-3.0 (SSOT: New HSK 2025 Hanzi & Handwritten lists)
  2. drkameleon/complete-hsk-vocabulary (Dictionary / Examples / Frequency only)
  3. skishore/makemeahanzi (graphics.txt, dictionary.txt)
  4. Unicode Unihan.zip (Unihan_Readings.txt, Unihan_Variants.txt)
'''

from __future__ import annotations

import hashlib
import subprocess
import urllib.request
import zipfile
from pathlib import Path

RAW_DIR = Path("raw_data")
RAW_DIR.mkdir(exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[GET] {url} -> {dest}")
    urllib.request.urlretrieve(url, dest)
    print(f"      OK ({dest.stat().st_size:,} bytes, sha256={sha256_file(dest)})")


def clone_or_pull(repo_url: str, dest: Path) -> None:
    if (dest / ".git").exists():
        print(f"[GIT] Updating {dest}")
        subprocess.run(["git", "-C", str(dest), "pull", "--ff-only"], check=True)
    else:
        print(f"[GIT] Shallow cloning {repo_url} -> {dest}")
        subprocess.run(["git", "clone", "--depth", "1", repo_url, str(dest)], check=True)


def main() -> None:
    clone_or_pull("https://github.com/krmanik/HSK-3.0.git", RAW_DIR / "HSK-3.0")

    download(
        "https://raw.githubusercontent.com/drkameleon/complete-hsk-vocabulary/main/complete.json",
        RAW_DIR / "drkameleon" / "complete.json",
    )

    download(
        "https://raw.githubusercontent.com/skishore/makemeahanzi/master/graphics.txt",
        RAW_DIR / "makemeahanzi" / "graphics.txt",
    )
    download(
        "https://raw.githubusercontent.com/skishore/makemeahanzi/master/dictionary.txt",
        RAW_DIR / "makemeahanzi" / "dictionary.txt",
    )

    unihan_zip = RAW_DIR / "unihan" / "Unihan.zip"
    download("https://www.unicode.org/Public/UCD/latest/ucd/Unihan.zip", unihan_zip)
    with zipfile.ZipFile(unihan_zip, "r") as zf:
        for name in ("Unihan_Readings.txt", "Unihan_Variants.txt"):
            if name in zf.namelist():
                zf.extract(name, RAW_DIR / "unihan")
                extracted = RAW_DIR / "unihan" / name
                print(f"[ZIP] Extracted {extracted} (sha256={sha256_file(extracted)})")

    print("\nAll upstream datasets ready in ./raw_data/")


if __name__ == "__main__":
    main()
