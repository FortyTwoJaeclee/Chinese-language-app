"""Korean text rules (§3.9). ERROR level unless noted; calibrated to 0 errors on v1 data."""

from __future__ import annotations

import re
from typing import List, Optional

HANGUL_RE = re.compile(r"[가-힣]")
_PAREN_RE = re.compile(r"\([^)]*\)")
_FW_PAREN_RE = re.compile(r"（[^）]*）")
_ACRONYM_RE = re.compile(r"(?<![A-Za-z])[A-Z]{2,6}(?![A-Za-z])")  # ASCII word boundary (\b would treat Hangul as \w)
_LATIN3_RE = re.compile(r"[A-Za-z]{3,}")
_NUMERIC_RE = re.compile(r"^[0-9０-９.,~%·\-\s()]+$")

GLOSS_MAX = 60
NOTE_MAX = 200
HUN_MAX = 60


def has_hangul(s: str) -> bool:
    return bool(HANGUL_RE.search(s or ""))


def gloss_errors(s) -> List[str]:
    if not isinstance(s, str) or not s.strip():
        return ["GLOSS empty or not a string"]
    errs = []
    if len(s) > GLOSS_MAX:
        errs.append(f"GLOSS longer than {GLOSS_MAX} chars: {s!r}")
    if "TODO" in s:
        errs.append(f"GLOSS contains TODO: {s!r}")
    stripped = _ACRONYM_RE.sub("", _FW_PAREN_RE.sub("", _PAREN_RE.sub("", s)))
    if _LATIN3_RE.search(stripped):
        errs.append(f"GLOSS contains English words: {s!r}")
    if not has_hangul(s) and not _NUMERIC_RE.match(s):
        errs.append(f"GLOSS has no Hangul: {s!r}")
    return errs


def note_errors(s) -> List[str]:
    if s is None:
        return []
    if not isinstance(s, str):
        return ["NOTE must be null or a string"]
    errs = []
    if len(s) > NOTE_MAX:
        errs.append(f"NOTE longer than {NOTE_MAX} chars")
    if "TODO" in s:
        errs.append(f"NOTE contains TODO: {s[:40]!r}")
    if not has_hangul(s):
        errs.append(f"NOTE has no Hangul: {s[:40]!r}")
    return errs


def hun_errors(s) -> List[str]:
    if not isinstance(s, str) or not s.strip():
        return ["HUN empty or not a string"]
    errs = []
    if len(s) > HUN_MAX:
        errs.append(f"HUN longer than {HUN_MAX} chars: {s!r}")
    if "TODO" in s:
        errs.append(f"HUN contains TODO: {s!r}")
    if not has_hangul(s):
        errs.append(f"HUN has no Hangul: {s!r}")
    return errs


def hun_warning(s: str, khangul: Optional[List[str]]) -> Optional[str]:
    """WARN (not error) when kHangul is non-empty and none of its readings appear in the hun_eum."""
    if not khangul or not isinstance(s, str):
        return None
    if any(r in s for r in khangul):
        return None
    return f"HUN {s!r} does not contain any kHangul reading {khangul}"
