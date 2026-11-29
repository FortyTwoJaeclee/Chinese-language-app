"""Unihan parsers and variant resolution rules (§3.4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Set

READING_FIELDS = ("kHangul", "kMandarin", "kDefinition")
VARIANT_FIELDS = ("kTraditionalVariant", "kSimplifiedVariant", "kSemanticVariant")


def _cp_to_char(tok: str) -> Optional[str]:
    cp = tok.split("<")[0]
    if not cp.startswith("U+"):
        return None
    return chr(int(cp[2:], 16))


def _iter_fields(path: Path, wanted: Iterable[str]):
    wanted = set(wanted)
    if not Path(path).exists():
        return
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            if not line or line[0] == "#":
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3 or parts[1] not in wanted:
                continue
            yield chr(int(parts[0][2:], 16)), parts[1], parts[2]


def parse_khangul(value: str) -> List[str]:
    """``발:0E 벌:0N`` → ``['발', '벌']``."""
    return list(dict.fromkeys(tok.split(":")[0] for tok in value.split() if tok))


def parse_variant_list(value: str) -> List[str]:
    out = [c for c in (_cp_to_char(t) for t in value.split()) if c]
    return list(dict.fromkeys(out))


@dataclass
class Unihan:
    khangul: Dict[str, List[str]] = field(default_factory=dict)
    mandarin: Dict[str, List[str]] = field(default_factory=dict)
    definition: Dict[str, str] = field(default_factory=dict)
    ktrad: Dict[str, List[str]] = field(default_factory=dict)
    ksimp: Dict[str, List[str]] = field(default_factory=dict)
    ksem: Dict[str, List[str]] = field(default_factory=dict)
    version: Optional[str] = None


def load_unihan(unihan_dir: Path) -> Unihan:
    u = Unihan()
    rd = Path(unihan_dir) / "Unihan_Readings.txt"
    vr = Path(unihan_dir) / "Unihan_Variants.txt"
    if rd.exists():
        with rd.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("# Unicode Version"):
                    u.version = line.split()[-1].strip()
                    break
    for ch, key, val in _iter_fields(rd, READING_FIELDS):
        if key == "kHangul":
            u.khangul[ch] = parse_khangul(val)
        elif key == "kMandarin":
            u.mandarin[ch] = val.split()
        else:
            u.definition[ch] = val
    for ch, key, val in _iter_fields(vr, VARIANT_FIELDS):
        lst = parse_variant_list(val)
        if not lst:
            continue
        if key == "kTraditionalVariant":
            u.ktrad[ch] = lst
        elif key == "kSimplifiedVariant":
            u.ksimp[ch] = lst
        else:
            u.ksem[ch] = lst
    return u


def is_big5(ch: str) -> bool:
    try:
        ch.encode("big5")
        return True
    except UnicodeEncodeError:
        return False


def traditional_variants_for(ch: str, ktrad: Dict[str, List[str]]) -> List[str]:
    """§3.4: Unihan 18 lists the char itself for pure simplified chars; drop that unless Big5."""
    t = list(dict.fromkeys(ktrad.get(ch, [ch])))
    if ch in t and len(t) > 1 and not is_big5(ch):
        t.remove(ch)
    return t


def is_traditional_only(ch: str, ksimp: Dict[str, List[str]]) -> bool:
    s = ksimp.get(ch)
    return bool(s) and ch not in s


def resolve_simplified_ref(
    t: str,
    u: Unihan,
    cedict_t2s: Dict[str, List[str]],
    in_dataset: Callable[[str], bool],
    sort_key: Callable[[str], tuple],
    compound_ref: Optional[str] = None,
) -> Dict:
    """Return ``{simplified_ref, simplified_ref_resolved, sibling_traditionals}`` for a traditional-only char.

    Prefer direct Unihan links, then dictionary spellings. A semantic variant
    supports a link only when the proposed simplified character links back to T.
    """
    uset = [c for c in u.ksimp.get(t, []) if c != t]
    kept = sorted({c for c in uset if in_dataset(c)}, key=sort_key)
    if not kept:
        kept = sorted({c for c in cedict_t2s.get(t, []) if c != t and in_dataset(c)}, key=sort_key)
    if not kept and compound_ref and in_dataset(compound_ref):
        kept = [compound_ref]
    if not kept:
        kept = sorted({c for sem in u.ksem.get(t, []) for c in u.ksimp.get(sem, [])
                       if c != t and in_dataset(c) and t in u.ktrad.get(c, [])}, key=sort_key)
    if kept:
        ref, resolved = kept, True
    else:
        ref, resolved = uset, False
    siblings: List[str] = []
    if ref:
        siblings = [x for x in traditional_variants_for(ref[0], u.ktrad) if x != t]
    return {"simplified_ref": ref, "simplified_ref_resolved": resolved, "sibling_traditionals": siblings}
