"""Thin jsonschema wrapper that loads ``schemas/*.schema.json``.

If jsonschema is not installed this exits with an install hint — never a silent skip.
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, List

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"

SCHEMA_NAMES = (
    "hanzi_chunk", "words_chunk", "catalog", "search_index", "audio_index",
    "batch_input_hanzi", "batch_input_words", "loc_hanzi", "loc_words",
)


def _require_jsonschema():
    try:
        import jsonschema  # noqa: F401
    except ImportError:  # pragma: no cover - exercised only without the dependency
        sys.stderr.write(
            "ERROR: the 'jsonschema' package is required for schema validation.\n"
            "       Install it with: python3 -m pip install -r requirements.txt\n"
        )
        sys.exit(2)
    return sys.modules["jsonschema"]


@lru_cache(maxsize=None)
def load_schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _validator(name: str):
    js = _require_jsonschema()
    schema = load_schema(name)
    cls = js.Draft202012Validator
    cls.check_schema(schema)
    return cls(schema)


def schema_errors(name: str, obj: Any, limit: int = 50) -> List[str]:
    v = _validator(name)
    out = []
    for err in v.iter_errors(obj):
        path = "/".join(str(p) for p in err.absolute_path)
        out.append(f"[{name}] /{path}: {err.message[:300]}")
        if len(out) >= limit:
            break
    return out


@lru_cache(maxsize=None)
def _def_validator(name: str, defname: str):
    js = _require_jsonschema()
    base = load_schema(name)
    schema = {"$schema": base["$schema"], "$defs": base["$defs"], "$ref": f"#/$defs/{defname}"}
    return js.Draft202012Validator(schema)


def def_errors(name: str, defname: str, obj: Any, limit: int = 20) -> List[str]:
    """Validate ``obj`` against ``$defs/<defname>`` of schema ``name``."""
    out = []
    for err in _def_validator(name, defname).iter_errors(obj):
        path = "/".join(str(p) for p in err.absolute_path)
        out.append(f"[{name}#{defname}] /{path}: {err.message[:300]}")
        if len(out) >= limit:
            break
    return out
