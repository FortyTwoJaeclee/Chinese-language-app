import json

import etl_pipeline as E
from conftest import fake_hanzi_loc, mini_chunk_plan
from lib import constants as K
from lib.io import write_json_atomic


def test_real_chunk_plan_sizes_and_names():
    plan = K.CHUNK_PLAN
    assert len(plan) == 6 + 3 + 9 + 5
    assert [c["count"] for c in plan[:6]] == [246, 125, 284, 441, 431, 413]
    assert [c["count"] for c in plan[6:9]] == [400, 400, 348]
    assert [c["count"] for c in plan[9:18]] == [500] * 8 + [384]
    assert [c["count"] for c in plan[18:]] == [500] * 4 + [102]
    assert plan[0]["file"] == "data/hsk_level_1.json" and plan[6]["file"] == "data/hsk_level_7_9_part1.json"
    assert plan[9]["key"] == "ext_p01" and plan[17]["file"] == "data/ext_simp_part09.json"
    assert plan[-1]["key"] == "trad_p05" and plan[-1]["file"] == "data/trad_only_part05.json"
    assert plan[0]["id_first"] == 1 and plan[5]["id_last"] == 1940 and plan[8]["id_last"] == 3088
    assert plan[17]["id_last"] == 7472 and plan[-1]["id_last"] == 9574
    for a, b in zip(plan, plan[1:]):
        assert b["id_first"] == a["id_last"] + 1
    assert plan[6]["label_ko"] == "HSK 7-9급 (1/3)" and plan[10]["label_ko"] == "확장 간체자 파트 2/9"
    assert plan[19]["label_ko"] == "번체 전용 파트 2/5" and plan[0]["label_ko"] == "HSK 1급"
    assert K.CHUNK_MAX_BYTES == 3145728


def test_global_ids_contiguous(mini_master):
    ids = [r["id"] for r in mini_master["characters"]]
    assert ids == list(range(1, len(ids) + 1))


def _split(tmp_path, master, monkeypatch, *extra):
    monkeypatch.setattr(K, "CHUNK_PLAN", mini_chunk_plan(master["characters"]))
    mp = tmp_path / "master.json"
    write_json_atomic(mp, master)
    return E.main(["split", "--master", str(mp), "--pwa-dir", str(tmp_path / "pwa"), *extra])


def test_deterministic_bytes_on_rebuild(tmp_path, monkeypatch, raw_mini, mini_master):
    assert _split(tmp_path / "a", mini_master, monkeypatch) == 0
    base = E.build_master(raw_mini)
    again = E.build_master(raw_mini, {r["char"]: fake_hanzi_loc(r) for r in base["characters"]})
    assert _split(tmp_path / "b", again, monkeypatch) == 0
    files = sorted(p.relative_to(tmp_path / "a") for p in (tmp_path / "a").rglob("*.json") if "pwa" in p.parts)
    assert files
    for f in files:
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes()
        assert "generated_at" not in (tmp_path / "a" / f).read_text(encoding="utf-8")


def test_chunk_byte_limit(tmp_path, monkeypatch, mini_master):
    assert _split(tmp_path, mini_master, monkeypatch, "--max-chunk-bytes", "1000") == 1


def test_incomplete_chunks_skipped(tmp_path, monkeypatch, raw_mini, capsys):
    master = E.build_master(raw_mini)  # unlocalized → TODO everywhere
    assert _split(tmp_path, master, monkeypatch) == 0
    assert not list((tmp_path / "pwa").rglob("*.json"))
    assert "WARN skipped" in capsys.readouterr().out
    assert _split(tmp_path, master, monkeypatch, "--require-complete") == 1


def test_chunk_meta(tmp_path, monkeypatch, mini_master):
    assert _split(tmp_path, mini_master, monkeypatch) == 0
    d = json.loads((tmp_path / "pwa" / "data" / "trad_only_part01.json").read_text(encoding="utf-8"))
    m = d["meta"]
    assert m["chunk_key"] == "trad_p01" and m["category"] == "traditional_only" and m["hsk_level"] is None
    assert m["total_characters"] == len(d["characters"]) and m["id_first"] == d["characters"][0]["id"]
