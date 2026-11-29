from lib.sources import unihan_dir
from lib.unihan import is_big5, is_traditional_only, load_unihan, parse_khangul, traditional_variants_for


def test_variants_from_fixture(raw_mini):
    u = load_unihan(unihan_dir(raw_mini))
    assert u.version == "18.0.0"
    # Unihan 18 lists 边 itself; 边 is not Big5 → self entry dropped.
    assert "边" in u.ktrad["边"]
    assert traditional_variants_for("边", u.ktrad) == ["邊"]
    # 后 is Big5 → self kept.
    assert traditional_variants_for("后", u.ktrad) == ["后", "後"]
    assert traditional_variants_for("发", u.ktrad) == ["發", "髮"]
    assert sorted(traditional_variants_for("干", u.ktrad)) == sorted(["干", "乾", "幹"])
    assert len(traditional_variants_for("干", u.ktrad)) == 3
    # No kTraditionalVariant → the char itself.
    assert traditional_variants_for("一", u.ktrad) == ["一"]


def test_is_big5():
    assert is_big5("後") and is_big5("后") and is_big5("邊")
    assert not is_big5("边") and not is_big5("线")


def test_traditional_only_rule(raw_mini):
    u = load_unihan(unihan_dir(raw_mini))
    assert is_traditional_only("發", u.ksimp)
    assert not is_traditional_only("边", u.ksimp)   # kSimplifiedVariant(边) == 边
    assert not is_traditional_only("一", u.ksimp)   # no kSimplifiedVariant


def test_parse_khangul():
    assert parse_khangul("발:0E 벌:0N 발:1") == ["발", "벌"]
