"""Small, deterministic file I/O helpers."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, List


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dumps(obj: Any, minify: bool = True) -> str:
    if minify:
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(obj, ensure_ascii=False, indent=2)


def write_json_atomic(path: Path, obj: Any, minify: bool = True) -> int:
    """Write JSON via a temp file + os.replace. Returns the number of bytes written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dumps(obj, minify).encode("utf-8")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return len(data)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def sha12(path: Path) -> str:
    return sha256_file(path)[:12]


def read_lines_utf8(path: Path) -> List[str]:
    """Read lines, stripping a BOM, surrounding whitespace and blank lines."""
    text = Path(path).read_text(encoding="utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    out = []
    for line in text.splitlines():
        s = line.strip().lstrip("﻿")
        if s:
            out.append(s)
    return out
