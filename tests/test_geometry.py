import math

import pytest

from lib.geometry import PATH_D_RE, is_safe_path_d, normalize_medians, normalize_svg_path_y


def test_absolute_commands_flip_y():
    assert normalize_svg_path_y("M 10 100 L 20 200 Z") == "M 10 800 L 20 700 Z"
    assert normalize_svg_path_y("H 50 V 100") == "H 50 V 800"
    assert normalize_svg_path_y("Q 1 2 3 4") == "Q 1 898 3 896"
    assert normalize_svg_path_y("C 1 2 3 4 5 6") == "C 1 898 3 896 5 894"
    assert normalize_svg_path_y("S 1 2 3 4") == "S 1 898 3 896"
    assert normalize_svg_path_y("T 7 8") == "T 7 892"


def test_relative_commands_negate_dy():
    assert normalize_svg_path_y("m 10 10 l 5 -5 h 3 v 4 z") == "m 10 -10 l 5 5 h 3 v -4 z"
    assert normalize_svg_path_y("q 1 2 3 4") == "q 1 -2 3 -4"
    assert normalize_svg_path_y("c 1 2 3 4 5 6") == "c 1 -2 3 -4 5 -6"


def test_arc_flips_sweep_and_rotation():
    assert normalize_svg_path_y("A 5 6 30 0 1 10 100") == "A 5 6 -30 0 0 10 800"
    assert normalize_svg_path_y("a 5 6 0 1 0 10 10") == "a 5 6 0 1 1 10 -10"


def test_implicit_lineto_after_moveto():
    assert normalize_svg_path_y("M 0 0 10 10 20 20") == "M 0 900 L 10 890 L 20 880"
    assert normalize_svg_path_y("m 0 0 10 10") == "m 0 0 l 10 -10"


def test_double_application_restores_input():
    raw = "M 517 808 Q 466 771 334 728 Q 328 719 334 716 L 501 742 C 1 2 3 4 5 6 Z"
    assert normalize_svg_path_y(normalize_svg_path_y(raw)) == raw


def test_malformed_path_raises():
    with pytest.raises(ValueError):
        normalize_svg_path_y("10 10")
    with pytest.raises(ValueError):
        normalize_svg_path_y("M 10")


def test_median_vectors():
    meds, vecs = normalize_medians([[[0, 900], [300, 500]]])
    assert meds == [[[0.0, 0.0], [300.0, 400.0]]]
    v = vecs[0]
    assert v["start"] == [0.0, 0.0] and v["end"] == [300.0, 400.0]
    assert v["length"] == 500.0
    assert v["angle_deg"] == round(math.degrees(math.atan2(400, 300)), 2)


def test_path_d_regex():
    assert PATH_D_RE.match("M 1 2 L 3.5e2 -4 Z")
    assert not is_safe_path_d('M 1 2"/><script>')
    assert not is_safe_path_d("M 1 2 " + "L 1 1 " * 5000)
    assert not is_safe_path_d("")
