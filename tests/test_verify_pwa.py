import json

import verify_pwa as VP
from lib.keys import audio_filename


def _errs(pwa, **kw):
    errs, _ = VP.verify_pwa(pwa, **kw)
    return errs


def test_fixture_passes(full_pwa):
    assert _errs(full_pwa) == []
    assert VP.main([str(full_pwa)]) == 0


def _edit(pwa, rel, old, new):
    p = pwa / rel
    t = p.read_text(encoding="utf-8")
    assert old in t
    p.write_text(t.replace(old, new), encoding="utf-8")


def test_runtime_yflip(full_pwa):
    (full_pwa / "js" / "board.js").write_text("g.setAttribute('transform', 'scale(1, -1)');\n", encoding="utf-8")
    _edit(full_pwa, "sw.js", "'./js/app.js'", "'./js/app.js', './js/board.js'")
    assert any("YFLIP" in e for e in _errs(full_pwa))


def test_innerhtml(full_pwa):
    (full_pwa / "js" / "app.js").write_text(VP_APP + "el.innerHTML = x;\n", encoding="utf-8")
    assert any("innerHTML" in e for e in _errs(full_pwa))


VP_APP = "navigator.serviceWorker.register('./sw.js', { scope: './' });\n"


def test_inline_script(full_pwa):
    _edit(full_pwa, "index.html", "</body>", "<script>alert(1)</script></body>")
    assert any("inline <script>" in e for e in _errs(full_pwa))


def test_unsafe_inline_csp(full_pwa):
    _edit(full_pwa, "index.html", "script-src 'self'", "script-src 'self' 'unsafe-inline'")
    assert any("unsafe-inline" in e for e in _errs(full_pwa))


def test_style_attribute_and_handler(full_pwa):
    _edit(full_pwa, "index.html", '<main id="app">', '<main id="app" style="x" onclick="y()">')
    errs = _errs(full_pwa)
    assert any("style=" in e for e in errs) and any("on*=" in e for e in errs)


def test_wrong_cache_name(full_pwa):
    _edit(full_pwa, "sw.js", "hsk30-hanzi-pwa-v6", "hsk30-hanzi-pwa-v5")
    assert any("CACHE_NAME" in e for e in _errs(full_pwa))


def test_assets_mismatch(full_pwa):
    (full_pwa / "js" / "extra.js").write_text("export const x = 1;\n", encoding="utf-8")
    assert any("ASSETS mismatch" in e for e in _errs(full_pwa))


def test_missing_audio(full_pwa):
    (full_pwa / "audio" / audio_filename("爱")).unlink()
    assert any("AUDIO" in e for e in _errs(full_pwa))


def test_duplicate_audio_hash(full_pwa):
    a = full_pwa / "audio"
    (a / audio_filename("爱")).write_bytes((a / audio_filename("边")).read_bytes())
    assert any("identical audio" in e for e in _errs(full_pwa))
    assert not any("identical audio" in e for e in _errs(full_pwa, skip_audio_hash=True))


def test_oversized_file(full_pwa, monkeypatch):
    monkeypatch.setattr(VP, "MAX_FILE", 1000)
    assert any("SIZE" in e for e in _errs(full_pwa))


def test_catalog_file_tampered(full_pwa):
    p = full_pwa / "data" / "hsk_level_1.json"
    p.write_bytes(p.read_bytes() + b"\n")
    assert any("bytes/sha mismatch" in e for e in _errs(full_pwa))


def test_manifest_and_icons(full_pwa):
    m = json.loads((full_pwa / "manifest.json").read_text(encoding="utf-8"))
    m["start_url"] = "/"
    m["icons"][0]["sizes"] = "180x180"
    (full_pwa / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    errs = _errs(full_pwa)
    assert any("start_url" in e for e in errs) and any("ICON" in e for e in errs)


def test_expect_complete_audio_count(full_pwa):
    assert any("18969" in e for e in _errs(full_pwa, expect_complete=True))
