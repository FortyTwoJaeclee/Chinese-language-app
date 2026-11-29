import json

import build_catalog
import verify_master as VM
from lib.io import write_json_atomic


def _run(pwa, raw_mini=None, *extra):
    args = ["--catalog", str(pwa / "data" / "catalog.json")]
    if raw_mini:
        args += ["--data-dir", str(raw_mini)]
    return VM.main(args + list(extra))


def _mutate(pwa, file, fn):
    p = pwa / file
    d = json.loads(p.read_text(encoding="utf-8"))
    fn(d)
    write_json_atomic(p, d)
    build_catalog.main(["--pwa-dir", str(pwa), "--generated-at", "2026-01-01T00:00:00Z"])


def test_fixture_passes(mini_pwa, raw_mini):
    assert _run(mini_pwa, raw_mini) == 0


def test_master_mode(tmp_path, mini_master):
    write_json_atomic(tmp_path / "m.json", mini_master)
    assert VM.main([str(tmp_path / "m.json")]) == 0


def test_catalog_sha_mismatch(mini_pwa):
    p = mini_pwa / "data" / "hsk_level_1.json"
    p.write_bytes(p.read_bytes() + b" ")
    assert _run(mini_pwa) == 1


def test_self_variant_and_1n(mini_pwa):
    def f(d):
        for c in d["characters"]:
            if c["char"] == "边":
                c["traditional_variants"].insert(0, dict(c["traditional_variants"][0], trad="边", is_same_as_simplified=True))
                c["qa_flags"]["has_1_to_n_traditional"] = True
    _mutate(mini_pwa, "data/hsk_level_1.json", f)
    assert _run(mini_pwa) == 1


def test_todo_and_ko_rules(mini_pwa):
    def f(d):
        d["characters"][0]["readings"][0]["modern_meanings_ko"][0] = "TODO: love"
    _mutate(mini_pwa, "data/hsk_level_1.json", f)
    assert _run(mini_pwa) == 1


def test_geometry_bounds_and_polyphone(mini_pwa):
    def f(d):
        d["characters"][0]["geometry"]["medians"][0][0] = [5000, 5000]
        d["characters"][1]["is_polyphone"] = not d["characters"][1]["is_polyphone"]
    _mutate(mini_pwa, "data/hsk_level_1.json", f)
    assert _run(mini_pwa) == 1


def test_traditional_only_rules(mini_pwa):
    def f(d):
        c = d["characters"][0]
        c["simplified_ref"] = [c["char"]]
    _mutate(mini_pwa, "data/trad_only_part01.json", f)
    assert _run(mini_pwa) == 1


def test_ssot_order_checked_with_data_dir(mini_pwa, raw_mini):
    def f(d):
        cs = d["characters"]
        cs[0]["char"], cs[1]["char"] = cs[1]["char"], cs[0]["char"]
    _mutate(mini_pwa, "data/hsk_level_1.json", f)
    assert _run(mini_pwa, raw_mini) == 1


def test_oversized_chunk(mini_pwa, monkeypatch):
    from lib import constants as K
    monkeypatch.setattr(K, "CHUNK_MAX_BYTES", 1000)
    assert _run(mini_pwa) == 1


def test_expect_complete_fails_on_fixture(mini_pwa):
    assert _run(mini_pwa, None, "--expect-complete") == 1
