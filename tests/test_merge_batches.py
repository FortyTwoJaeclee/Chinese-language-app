import json

import etl_pipeline as E
import merge_ko_batches as M
from conftest import fake_hanzi_loc
from lib.io import write_json_atomic


def _export(tmp_path, master, set_name="ext_simp", size="3"):
    write_json_atomic(tmp_path / "master.json", master)
    out = tmp_path / "batches" / set_name
    assert E.main(["export-batches", "--master", str(tmp_path / "master.json"), "--set", set_name,
                   "--out-dir", str(out), "--batch-size", size]) == 0
    return out


def _loc_for(in_path, master):
    by = {r["char"]: r for r in master["characters"]}
    items = json.loads(in_path.read_text(encoding="utf-8"))["items"]
    return {it["char"]: fake_hanzi_loc(by[it["char"]]) for it in items}


def _status(tmp_path, capsys, set_name="ext_simp"):
    capsys.readouterr()
    assert M.main(["--set", set_name, "--batches-dir", str(tmp_path / "batches"), "--status", "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_export_is_deterministic_and_guarded(tmp_path, mini_master):
    out = _export(tmp_path, mini_master)
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert man["set"] == "ext_simp" and man["batch_total"] == len(list(out.glob("in_*.json")))
    first = json.loads((out / "in_001.json").read_text(encoding="utf-8"))
    assert first["schema"] == "loc_hanzi_v2" and first["instructions_ref"] == "docs/LOCALIZATION_GUIDE.md"
    from lib.schema_check import schema_errors
    assert schema_errors("batch_input_hanzi", first) == []
    # Re-export identical → ok; a different existing file → exit 1 unless --force.
    _export(tmp_path, mini_master)
    (out / "in_001.json").write_text("{}", encoding="utf-8")
    args = ["export-batches", "--master", str(tmp_path / "master.json"), "--set", "ext_simp", "--out-dir", str(out),
            "--batch-size", "3"]
    assert E.main(args) == 1
    assert E.main(args + ["--force"]) == 0


def test_status_strict_tmp_and_merge(tmp_path, mini_master, capsys):
    out = _export(tmp_path, mini_master)
    ins = sorted(out.glob("in_*.json"))
    assert len(ins) >= 3
    # batch 1 valid, batch 2 invalid (key-set mismatch), batch 3 only a .tmp (pending)
    loc1 = _loc_for(ins[0], mini_master)
    (out / "loc_001.json").write_text(json.dumps(loc1, ensure_ascii=False), encoding="utf-8")
    loc2 = _loc_for(ins[1], mini_master)
    loc2.pop(next(iter(loc2)))
    (out / "loc_002.json").write_text(json.dumps(loc2, ensure_ascii=False), encoding="utf-8")
    (out / "loc_003.json.tmp").write_text(json.dumps(_loc_for(ins[2], mini_master), ensure_ascii=False), encoding="utf-8")
    st = _status(tmp_path, capsys)
    assert st["done"] == [1] and st["invalid"] == [2] and 3 in st["pending"]
    dest = tmp_path / "dist" / "ko_loc_ext_simp.json"
    base = ["--set", "ext_simp", "--batches-dir", str(tmp_path / "batches"), "--out", str(dest),
            "--report", str(tmp_path / "dist" / "r.json")]
    assert M.main(base) == 0
    merged = json.loads(dest.read_text(encoding="utf-8"))
    assert set(merged) == set(loc1)
    dest.write_text('{"previous":"release"}', encoding="utf-8")
    assert M.main(base + ["--strict"]) == 1
    assert json.loads(dest.read_text()) == {"previous": "release"}
    # --validate-only
    assert M.main(["--set", "ext_simp", "--batches-dir", str(tmp_path / "batches"), "--validate-only", str(out / "loc_001.json")]) == 0
    assert M.main(["--set", "ext_simp", "--batches-dir", str(tmp_path / "batches"), "--validate-only", str(out / "loc_002.json")]) == 1


def test_duplicates_and_compat_ideograph(tmp_path, mini_master, capsys):
    out = _export(tmp_path, mini_master)
    ins = sorted(out.glob("in_*.json"))
    loc1 = _loc_for(ins[0], mini_master)
    (out / "loc_001.json").write_text(json.dumps(loc1, ensure_ascii=False), encoding="utf-8")
    # Same keys in batch 2 → invalid (key-set mismatch) and would be duplicates.
    (out / "loc_002.json").write_text(json.dumps(loc1, ensure_ascii=False), encoding="utf-8")
    st = _status(tmp_path, capsys)
    assert 2 in st["invalid"]
    rows, _ = M.scan("ext_simp", tmp_path / "batches")
    rows[1]["status"], rows[1]["data"] = "done", loc1
    _, dups = M.merge(rows)
    assert dups
    inp = json.loads(ins[0].read_text(encoding="utf-8"))
    bad = dict(loc1)
    k = next(iter(bad))
    bad["不"] = bad.pop(k)
    errs = M.validate_batch("ext_simp", inp, bad)
    assert any("compatibility" in e or "F900" in e or "pattern" in e for e in errs)


def test_strict_json_rejects_duplicate_keys_and_fences(tmp_path):
    import pytest

    p = tmp_path / "loc_001.json"
    p.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(ValueError):
        M._strict_load(p)
    p.write_text('```json\n{}\n```', encoding="utf-8")
    with pytest.raises(ValueError):
        M._strict_load(p)


def test_words_set(tmp_path, raw_mini, capsys):
    import build_words as BW

    wm = BW.build_master(raw_mini)
    write_json_atomic(tmp_path / "wm.json", wm)
    out = tmp_path / "batches" / "words"
    assert BW.main(["export-batches", "--master", str(tmp_path / "wm.json"), "--out-dir", str(out), "--batch-size", "100"]) == 0
    inp = json.loads((out / "in_001.json").read_text(encoding="utf-8"))
    from lib.schema_check import schema_errors
    assert schema_errors("batch_input_words", inp) == []
    sib = next(it for it in inp["items"] if it["entry"] == "点1")["sibling_senses"]
    assert [s["entry"] for s in sib] == ["点2"]
    loc = {it["entry"]: {"meanings_ko": ["뜻"], "usage_note_ko": None} for it in inp["items"]}
    (out / "loc_001.json").write_text(json.dumps(loc, ensure_ascii=False), encoding="utf-8")
    dest = tmp_path / "dist" / "words_ko_loc.json"
    assert M.main(["--set", "words", "--batches-dir", str(tmp_path / "batches"), "--out", str(dest), "--strict",
                   "--report", str(tmp_path / "dist" / "r.json")]) == 0
    assert set(json.loads(dest.read_text(encoding="utf-8"))) == set(loc)
