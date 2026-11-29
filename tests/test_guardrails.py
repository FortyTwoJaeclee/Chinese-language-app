import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
YFLIP = re.compile(r"scale\(\s*1\s*,\s*-1\s*\)")


def test_no_runtime_yflip_in_pwa_or_pdf_builder():
    files = [p for ext in ("*.html", "*.js", "*.css") for p in (ROOT / "pwa").rglob(ext)]
    files.append(ROOT / "scripts" / "build_pdf.py")
    hits = [str(p.relative_to(ROOT)) for p in files if YFLIP.search(p.read_text(encoding="utf-8", errors="replace"))]
    assert hits == []


@pytest.mark.skipif(shutil.which("git") is None or not (ROOT / ".git").exists(), reason="needs a git checkout")
@pytest.mark.parametrize("path", ["raw_data", "dist", "batches", ".venv", "node_modules", "foo.keystore", "foo.jks",
                                  "android_capacitor/android"])
def test_gitignore_covers(path):
    r = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path])
    assert r.returncode == 0, f"{path} is not ignored"


def test_no_script_references_v1_sample():
    for p in (ROOT / "scripts").rglob("*.py"):
        t = p.read_text(encoding="utf-8")
        assert "master_hsk30_2025_sample" not in t, p
        assert "schema_hsk30_2025.json" not in t, p


def test_schemas_are_valid_draft_2020_12():
    import json

    import jsonschema

    names = sorted(p.name for p in (ROOT / "schemas").glob("*.schema.json"))
    assert names == sorted(f"{n}.schema.json" for n in (
        "hanzi_chunk", "words_chunk", "catalog", "search_index", "audio_index",
        "batch_input_hanzi", "batch_input_words", "loc_hanzi", "loc_words"))
    for n in names:
        s = json.loads((ROOT / "schemas" / n).read_text(encoding="utf-8"))
        assert s["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        jsonschema.Draft202012Validator.check_schema(s)
