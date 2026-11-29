"""Shared pytest fixtures. All tests are offline and use synthetic fixtures under tests/fixtures/."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any, Dict, List

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

FIXTURES = ROOT / "tests" / "fixtures"
RAW_MINI = FIXTURES / "raw_mini"
V1_SAMPLE = FIXTURES / "v1_hsk_level_1_sample.json"

from lib import constants as K  # noqa: E402


@pytest.fixture
def raw_mini() -> Path:
    return RAW_MINI


@pytest.fixture
def v1_sample() -> Dict[str, Any]:
    return json.loads(V1_SAMPLE.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ fake localization

def fake_hanzi_loc(rec: Dict[str, Any]) -> Dict[str, Any]:
    """A valid Korean localization for one master record (any category)."""
    ch = rec["char"]
    readings = [{
        "pinyin": r["pinyin"] or "yī", "pinyin_numeric": r["pinyin_numeric"] if r["pinyin"] else "yi1",
        "modern_meanings_ko": ["뜻 하나", "뜻 둘"], "pos": ["n"], "usage_note_ko": None,
    } for r in rec["readings"]]
    if rec["category"] == "traditional_only":
        ref = rec["simplified_ref"][0]
        examples = [{"word": ref, "trad_word": ch, "pinyin": readings[0]["pinyin"], "meaning_ko": "예시 뜻"}]
        return {"readings": readings, "traditional_variants": {}, "examples": examples,
                "has_meaning_divergence_ko_zh": False, "hun_eum_ko": "훈 음", "distinction_note_ko": "구분 설명입니다."}
    tv = {t["trad"]: {"hun_eum_ko": "훈 음", "distinction_note_ko": None} for t in rec["traditional_variants"]}
    trad = rec["traditional_variants"][0]["trad"] if rec["traditional_variants"] else ch
    examples = [{"word": ch, "trad_word": trad, "pinyin": readings[0]["pinyin"], "meaning_ko": "예시 뜻"}]
    return {"readings": readings, "traditional_variants": tv, "examples": examples,
            "has_meaning_divergence_ko_zh": False}


def fake_words_loc(words: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {w["entry"]: {"meanings_ko": ["단어 뜻"], "usage_note_ko": None} for w in words}


def mini_chunk_plan(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """A chunk plan matching the fixture master (same key/file grammar as the real plan)."""
    plan: List[Dict[str, Any]] = []

    def add(key, file, cat, lvl, band, part, parts, recs, label):
        if recs:
            plan.append({"key": key, "file": file, "category": cat, "hsk_level": lvl, "hsk_band": band,
                         "part": part, "parts": parts, "count": len(recs), "label_ko": label,
                         "id_first": recs[0]["id"], "id_last": recs[-1]["id"]})

    for lvl in range(1, 7):
        rs = [r for r in records if r["category"] == "hsk" and r["hsk_level"] == lvl]
        add(f"hsk_{lvl}", f"data/hsk_level_{lvl}.json", "hsk", lvl, str(lvl), None, None, rs, f"HSK {lvl}급")
    rs = [r for r in records if r["category"] == "hsk" and r["hsk_level"] == 7]
    add("hsk_7_9_p1", "data/hsk_level_7_9_part1.json", "hsk", 7, "7-9", 1, 1, rs, "HSK 7-9급 (1/3)")
    rs = [r for r in records if r["category"] == "ext_simp"]
    add("ext_p01", "data/ext_simp_part01.json", "ext_simp", None, None, 1, 1, rs, "확장 간체자 파트 1/9")
    rs = [r for r in records if r["category"] == "traditional_only"]
    add("trad_p01", "data/trad_only_part01.json", "traditional_only", None, None, 1, 1, rs, "번체 전용 파트 1/5")
    return plan


def fake_mp3(tag: str) -> bytes:
    return (b"ID3\x03\x00\x00\x00" + ("TTS:" + tag).encode("utf-8") * 120)[:900]


def install_fake_edge_tts(monkeypatch, fail_texts=()):
    """Install a fake ``edge_tts`` module; ``fail_texts`` produce tiny (<500 byte) output."""
    calls: List[str] = []

    class Communicate:
        def __init__(self, text, voice, rate=None):
            self.text = text

        async def save(self, path):
            calls.append(self.text)
            data = b"x" if self.text in fail_texts else fake_mp3(self.text)
            Path(path).write_bytes(data)

    mod = types.ModuleType("edge_tts")
    mod.Communicate = Communicate
    monkeypatch.setitem(sys.modules, "edge_tts", mod)
    return calls


@pytest.fixture
def mini_master(raw_mini):
    import etl_pipeline as E

    base = E.build_master(raw_mini)
    loc = {r["char"]: fake_hanzi_loc(r) for r in base["characters"]}
    return E.build_master(raw_mini, loc)


@pytest.fixture
def mini_pwa(tmp_path, monkeypatch, raw_mini, mini_master):
    """A complete, verified mini PWA data tree built from the fixture (chunks, words, audio, catalog)."""
    import build_catalog
    import build_words
    import etl_pipeline as E
    import generate_missing_audio as G
    from lib.io import write_json_atomic
    from lib.keys import audio_filename, audio_keys_from_pwa

    pwa = tmp_path / "pwa"
    dist = tmp_path / "dist"
    plan = mini_chunk_plan(mini_master["characters"])
    monkeypatch.setattr(K, "CHUNK_PLAN", plan)
    bands = {}
    for r in mini_master["characters"]:
        if r["category"] == "hsk":
            bands.setdefault(r["hsk_band"], 0)
            bands[r["hsk_band"]] += int(r["is_handwritten"])
    monkeypatch.setattr(K, "HANDWRITTEN_COUNTS", {b: bands.get(b, 0) for b in K.BANDS})
    write_json_atomic(dist / "master_all.json", mini_master)
    assert E.main(["split", "--master", str(dist / "master_all.json"), "--pwa-dir", str(pwa)]) == 0

    wm = build_words.build_master(raw_mini)
    wm = build_words.build_master(raw_mini, fake_words_loc(wm["words"]))
    counts = {}
    for w in wm["words"]:
        counts[w["hsk_band"]] = counts.get(w["hsk_band"], 0) + 1
    monkeypatch.setattr(K, "WORD_BAND_COUNTS", {b: counts.get(b, 0) for b in K.BANDS})
    write_json_atomic(dist / "words_master.json", wm)
    assert build_words.main(["split", "--master", str(dist / "words_master.json"), "--pwa-dir", str(pwa)]) == 0

    keys, _ = audio_keys_from_pwa(pwa)
    (pwa / "audio").mkdir(parents=True, exist_ok=True)
    for k in keys:
        (pwa / "audio" / audio_filename(k)).write_bytes(fake_mp3(k))
    idx, missing = G.build_index(keys, pwa / "audio", raw_mini / "nonexistent", {}, {}, K.TTS_VOICE)
    assert not missing
    write_json_atomic(pwa / "audio" / "index.json", idx)
    assert build_catalog.main(["--pwa-dir", str(pwa), "--generated-at", "2026-01-01T00:00:00Z"]) == 0
    return pwa




def png_bytes(w: int, h: int) -> bytes:
    import struct
    import zlib

    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b"")


INDEX_HTML = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"/>
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'" />
<link rel="manifest" href="./manifest.json"/><link rel="stylesheet" href="./css/app.css"/>
<title>t</title></head><body><main id="app"></main>
<script type="module" src="./js/app.js"></script></body></html>
"""

SW_JS = """const CACHE_NAME = 'hsk30-hanzi-pwa-v6';
const ASSETS = [
  './', './index.html', './manifest.json', './icon-192.png', './icon-512.png',
  './data/catalog.json', './data/hsk_level_1.json', './audio/index.json',
  './css/app.css', './js/app.js'
];
// Range support: 206 + Content-Range
"""

APP_JS = "navigator.serviceWorker.register('./sw.js', { scope: './' });\n"

MANIFEST = {"id": "./", "start_url": "./", "scope": "./", "name": "t",
            "icons": [{"src": "./icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "./icon-512.png", "sizes": "512x512", "type": "image/png"}]}


@pytest.fixture
def full_pwa(mini_pwa):
    """mini_pwa plus a minimal static shell that satisfies the §2.8 contract."""
    (mini_pwa / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (mini_pwa / "sw.js").write_text(SW_JS, encoding="utf-8")
    (mini_pwa / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    (mini_pwa / "css").mkdir(exist_ok=True)
    (mini_pwa / "css" / "app.css").write_text("body{margin:0}\n", encoding="utf-8")
    (mini_pwa / "js").mkdir(exist_ok=True)
    (mini_pwa / "js" / "app.js").write_text(APP_JS, encoding="utf-8")
    (mini_pwa / "icon-192.png").write_bytes(png_bytes(192, 192))
    (mini_pwa / "icon-512.png").write_bytes(png_bytes(512, 512))
    return mini_pwa
