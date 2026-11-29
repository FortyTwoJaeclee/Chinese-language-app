"""SVG path / median Y-axis normalisation (moved unchanged from etl_pipeline.py)."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

RAW_ASCENT = 900.0
TOKEN_RE = re.compile(r"[MmLlHhVvQqCcTtSsAaZz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")

# Command parameter counts per SVG spec
CMD_ARITY = {
    "M": 2, "m": 2,
    "L": 2, "l": 2,
    "H": 1, "h": 1,
    "V": 1, "v": 1,
    "Q": 4, "q": 4,
    "C": 6, "c": 6,
    "T": 2, "t": 2,
    "S": 4, "s": 4,
    "A": 7, "a": 7,
    "Z": 0, "z": 0,
}


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def normalize_svg_path_y(raw_path: str, ascent: float = RAW_ASCENT) -> str:
    """
    Transform a Make Me a Hanzi SVG path from font space (Y-up, ascent=900)
    to standard top-left viewport space (0..1024, Y-down):
        absolute y' = ascent - y
        relative dy' = -dy
    Handles chained implicit coordinates and all standard SVG path commands.
    """
    tokens = TOKEN_RE.findall(raw_path)
    out: List[str] = []
    idx = 0
    current_cmd: Optional[str] = None

    while idx < len(tokens):
        tok = tokens[idx]
        if tok in CMD_ARITY:
            current_cmd = tok
            idx += 1
            if current_cmd in ("Z", "z"):
                out.append(current_cmd)
                continue
        elif current_cmd is None:
            raise ValueError(f"Malformed SVG path: unexpected token '{tok}' before command.")

        arity = CMD_ARITY[current_cmd]
        if idx + arity > len(tokens):
            raise ValueError(f"Incomplete parameters for SVG command '{current_cmd}'.")

        nums = [float(tokens[idx + k]) for k in range(arity)]
        idx += arity
        is_abs = current_cmd.isupper()

        if current_cmd in ("M", "m", "L", "l", "T", "t"):
            x, y = nums
            y_new = (ascent - y) if is_abs else -y
            out.append(f"{current_cmd} {_fmt_num(x)} {_fmt_num(y_new)}")
            # SVG spec: subsequent coordinate pairs after M/m are implicit L/l
            if current_cmd == "M":
                current_cmd = "L"
            elif current_cmd == "m":
                current_cmd = "l"
        elif current_cmd in ("H", "h"):
            out.append(f"{current_cmd} {_fmt_num(nums[0])}")
        elif current_cmd in ("V", "v"):
            y_new = (ascent - nums[0]) if is_abs else -nums[0]
            out.append(f"{current_cmd} {_fmt_num(y_new)}")
        elif current_cmd in ("Q", "q", "S", "s"):
            x1, y1, x2, y2 = nums
            y1_new = (ascent - y1) if is_abs else -y1
            y2_new = (ascent - y2) if is_abs else -y2
            out.append(
                f"{current_cmd} {_fmt_num(x1)} {_fmt_num(y1_new)} {_fmt_num(x2)} {_fmt_num(y2_new)}"
            )
        elif current_cmd in ("C", "c"):
            x1, y1, x2, y2, x3, y3 = nums
            y1_new = (ascent - y1) if is_abs else -y1
            y2_new = (ascent - y2) if is_abs else -y2
            y3_new = (ascent - y3) if is_abs else -y3
            out.append(
                f"{current_cmd} {_fmt_num(x1)} {_fmt_num(y1_new)} "
                f"{_fmt_num(x2)} {_fmt_num(y2_new)} {_fmt_num(x3)} {_fmt_num(y3_new)}"
            )
        elif current_cmd in ("A", "a"):
            rx, ry, rot, large_arc, sweep, x, y = nums
            y_new = (ascent - y) if is_abs else -y
            sweep_new = 0 if int(round(sweep)) == 1 else 1
            out.append(
                f"{current_cmd} {_fmt_num(rx)} {_fmt_num(ry)} {_fmt_num(-rot)} "
                f"{int(round(large_arc))} {sweep_new} {_fmt_num(x)} {_fmt_num(y_new)}"
            )

    return " ".join(out)


def normalize_medians(
    raw_medians: List[List[List[float]]], ascent: float = RAW_ASCENT
) -> Tuple[List[List[List[float]]], List[Dict[str, Any]]]:
    """
    Transform raw Make Me a Hanzi median polylines into standard top-left 0..1024 space
    and pre-compute stroke direction vectors for PWA grading and arrow indicators.
    """
    norm_medians: List[List[List[float]]] = []
    vectors: List[Dict[str, Any]] = []

    for stroke_pts in raw_medians:
        transformed = [[round(float(x), 2), round(ascent - float(y), 2)] for x, y in stroke_pts]
        norm_medians.append(transformed)

        total_len = 0.0
        for i in range(1, len(transformed)):
            dx = transformed[i][0] - transformed[i - 1][0]
            dy = transformed[i][1] - transformed[i - 1][1]
            total_len += math.hypot(dx, dy)

        start = transformed[0]
        end = transformed[-1]
        dx_net = end[0] - start[0]
        dy_net = end[1] - start[1]
        angle_deg = round(math.degrees(math.atan2(dy_net, dx_net)), 2)

        vectors.append({
            "start": start,
            "end": end,
            "length": round(total_len, 2),
            "angle_deg": angle_deg,
        })

    return norm_medians, vectors


# Allowed characters in a normalised SVG path ``d`` attribute (§2.1).
PATH_D_RE = re.compile(r"^[MmLlHhVvQqCcTtSsAaZz0-9eE.,+\-\s]+$")
PATH_D_MAX_LEN = 20000


def is_safe_path_d(d: str) -> bool:
    return isinstance(d, str) and 0 < len(d) <= PATH_D_MAX_LEN and bool(PATH_D_RE.match(d))
