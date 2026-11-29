import json

import generate_missing_audio as G
from conftest import fake_mp3, install_fake_edge_tts
from lib import constants as K
from lib.schema_check import schema_errors


def _run(tmp_path, raw_mini, *extra):
    return G.main(["--pwa-dir", str(tmp_path / "pwa"), "--data-dir", str(raw_mini), "--keys-from", "raw",
                   "--report", str(tmp_path / "dist" / "audio_report.json"), "--retries", "2", *extra])


def _idx(tmp_path):
    return json.loads((tmp_path / "pwa" / "audio" / "index.json").read_text(encoding="utf-8"))


def test_full_run_deny_override_radical(tmp_path, raw_mini, monkeypatch):
    calls = install_fake_edge_tts(monkeypatch)
    monkeypatch.setattr(G.asyncio, "sleep", _nosleep)
    up = raw_mini / "HSK-3.0" / "New HSK (2025)" / "Audio"
    aud = tmp_path / "pwa" / "audio"
    aud.mkdir(parents=True)
    # Pre-existing wrong copies: 地/得 still hold the shared upstream "de" recording (bug 2).
    (aud / "cmn-地.mp3").write_bytes((up / "cmn-地.mp3").read_bytes())
    (aud / "cmn-得.mp3").write_bytes((up / "cmn-得.mp3").read_bytes())
    assert _run(tmp_path, raw_mini) == 0
    idx = _idx(tmp_path)
    assert schema_errors("audio_index", idx) == []
    items = idx["items"]
    # deny list → TTS of the glyph; sense keys → native copy of the upstream "de" recording
    assert items["地"] == "t" and items["得"] == "t"
    assert "地" in calls and "得" in calls
    assert items["地__de5"] == "n" and items["得__de5"] == "n"
    assert (aud / "cmn-地__de5.mp3").read_bytes() == (up / "cmn-地.mp3").read_bytes()
    assert (aud / "cmn-地.mp3").read_bytes() != (up / "cmn-地.mp3").read_bytes()
    # radical form → substitute text 冫, marked "s"
    assert items["⺀"] == "s" and "冫" in calls and "⺀" not in calls
    # native copies
    assert items["爱"] == "n" and items["有点儿"] == "n"
    # < 500-byte upstream file is not copied → TTS
    assert items["儿"] == "t"
    assert idx["count"] == len(items) == idx["native"] + idx["tts"]
    report = json.loads((tmp_path / "dist" / "audio_report.json").read_text(encoding="utf-8"))
    assert sorted(report["deny_native_reset"]) == ["地", "得"]
    allowed = report["duplicate_groups_allowed"]
    assert ["屡", "缕"] in allowed and ["地__de5", "得__de5"] in allowed
    assert report["duplicate_groups_violating"] == []
    assert not list(aud.glob("*.part"))


async def _nosleep(*_a, **_k):
    return None


def test_part_atomicity_and_failure(tmp_path, raw_mini, monkeypatch):
    install_fake_edge_tts(monkeypatch, fail_texts={"發"})
    monkeypatch.setattr(G.asyncio, "sleep", _nosleep)
    monkeypatch.setattr(G, "homophone_substitute", lambda *a, **k: None)
    rc = _run(tmp_path, raw_mini, "--only-keys", "發")
    aud = tmp_path / "pwa" / "audio"
    assert rc == 1  # required keys missing
    assert not (aud / "cmn-發.mp3").exists()
    assert not list(aud.glob("*.part"))


def test_homophone_substitution(tmp_path, raw_mini, monkeypatch):
    calls = install_fake_edge_tts(monkeypatch, fail_texts={"髮"})
    monkeypatch.setattr(G.asyncio, "sleep", _nosleep)
    monkeypatch.setattr(G, "homophone_substitute", lambda key, *a: "发" if key == "髮" else None)
    _run(tmp_path, raw_mini, "--only-keys", "髮")
    report = json.loads((tmp_path / "dist" / "audio_report.json").read_text(encoding="utf-8"))
    assert report["homophone_substitutions"] == {"髮": "发"}
    assert "发" in calls


def test_homophone_picks_most_frequent():
    pm = {"髮": "fà", "发": "fà", "珐": "fà", "地": "fà"}
    assert G.homophone_substitute("髮", pm, {"发": 9, "珐": 3000, "地": 1}) == "发"  # 地 is deny-listed
    assert G.homophone_substitute("髮", pm, {}) is None


def test_duplicate_audit(tmp_path):
    d = tmp_path
    for k, tag in (("屡", "a"), ("缕", "a"), ("地", "b"), ("得", "b"), ("爱", "c")):
        (d / f"cmn-{k}.mp3").write_bytes(fake_mp3(tag))
    pm = {"屡": "lǚ", "缕": "lǚ", "地": "dì", "得": "dé", "爱": "ài"}
    allowed, bad = G.duplicate_audit(list(pm), d, pm)
    assert allowed == [["屡", "缕"]] and bad == [["地", "得"]]


def test_dry_run_writes_nothing(tmp_path, raw_mini):
    assert _run(tmp_path, raw_mini, "--dry-run", "--no-tts") == 0
    assert not (tmp_path / "pwa" / "audio" / "index.json").exists()
    assert not list((tmp_path / "pwa" / "audio").glob("*.mp3"))


def test_constants():
    assert K.DENY_NATIVE == {"地", "得"}
    assert K.SENSE_AUDIO_OVERRIDES == {"地": "地__de5", "得": "得__de5"}
    assert K.EXPECTED_AUDIO_FILES == 18969
