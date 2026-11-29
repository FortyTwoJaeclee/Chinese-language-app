import etl_pipeline as E
from lib.sources import load_mmah, load_ssot_hanzi, unihan_dir
from lib.unihan import Unihan, load_unihan, resolve_simplified_ref


def test_partition(raw_mini):
    ssot = load_ssot_hanzi(raw_mini)
    g, _ = load_mmah(raw_mini)
    cats = E.classify(ssot, g, load_unihan(unihan_dir(raw_mini)))
    assert set(cats["hsk"]) == {s["char"] for s in ssot}
    assert {"發", "髮", "線", "邊", "後", "幹"} <= set(cats["traditional_only"])
    assert {"一", "屡", "⺀", "乾"} <= set(cats["ext_simp"])
    total = sum(len(v) for v in cats.values())
    assert total == len(g)
    assert not set(cats["hsk"]) & set(cats["traditional_only"])


def test_missing_hsk_graphics_is_source_error(raw_mini):
    import pytest

    ssot = load_ssot_hanzi(raw_mini) + [{"char": "龍", "hsk_band": "1", "hsk_level": 1, "is_handwritten": False}]
    g, _ = load_mmah(raw_mini)
    with pytest.raises(E.SourceError):
        E.classify(ssot, g, load_unihan(unihan_dir(raw_mini)))


def test_resolve_simplified_ref_cedict_wins_over_unihan(mini_master):
    by = {r["char"]: r for r in mini_master["characters"]}
    # kSimplifiedVariant(線) = 缐 (not in the dataset) → CEDICT 線→线.
    assert by["線"]["simplified_ref"] == ["线"] and by["線"]["simplified_ref_resolved"] is True
    assert by["發"]["sibling_traditionals"] == ["髮"]
    assert by["髮"]["sibling_traditionals"] == ["發"]
    assert by["發"]["qa_flags"]["has_1_to_n_traditional"] is True
    assert by["時"]["qa_flags"]["has_1_to_n_traditional"] is False


def _key(c):
    return (0, ord(c))


def test_resolve_fallback_chain_semantic_variant():
    u = Unihan(ksimp={"T": ["X"], "S2": ["s"]}, ksem={"T": ["S2"]}, ktrad={"s": ["T", "S2"]})
    r = resolve_simplified_ref("T", u, {}, lambda c: c == "s", _key)
    assert r == {"simplified_ref": ["s"], "simplified_ref_resolved": True, "sibling_traditionals": ["S2"]}


def test_resolve_unresolved_case():
    u = Unihan(ksimp={"T": ["X"]})
    r = resolve_simplified_ref("T", u, {}, lambda c: False, _key)
    assert r["simplified_ref"] == ["X"] and r["simplified_ref_resolved"] is False


def test_direct_spelling_takes_precedence_over_semantic_relative():
    u = Unihan(ksimp={"簫": ["箫"], "燒": ["烧"]}, ksem={"簫": ["燒"]})
    r = resolve_simplified_ref("簫", u, {}, lambda c: c in {"烧", "箫"}, _key)
    assert r["simplified_ref"] == ["箫"]


def test_ordering(mini_master):
    recs = mini_master["characters"]
    cats = [r["category"] for r in recs]
    assert cats == sorted(cats, key=["hsk", "ext_simp", "traditional_only"].index)
    ext = [r for r in recs if r["category"] == "ext_simp"]
    keys = [(r["frequency_rank"] or float("inf"), ord(r["char"])) for r in ext]
    assert keys == sorted(keys)
    ids = {r["char"]: r["id"] for r in recs}
    trad = [r for r in recs if r["category"] == "traditional_only"]
    tk = [(min([ids[s] for s in r["simplified_ref"] if s in ids] or [float("inf")]), ord(r["char"])) for r in trad]
    assert tk == sorted(tk)
