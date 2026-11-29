import json

import build_catalog
import verify_words as VW
from lib.io import write_json_atomic


def _run(pwa, raw_mini=None, *extra):
    args = ["--catalog", str(pwa / "data" / "catalog.json")]
    if raw_mini:
        args += ["--data-dir", str(raw_mini)]
    return VW.main(args + list(extra))


def _mutate(pwa, fn, file="words/words_level_1.json"):
    p = pwa / file
    d = json.loads(p.read_text(encoding="utf-8"))
    fn(d)
    write_json_atomic(p, d)
    build_catalog.main(["--pwa-dir", str(pwa), "--generated-at", "2026-01-01T00:00:00Z"])


def test_fixture_passes(mini_pwa, raw_mini):
    assert _run(mini_pwa, raw_mini) == 0


def test_zero_word_chunks_passes(tmp_path):
    (tmp_path / "data").mkdir()
    assert build_catalog.main(["--pwa-dir", str(tmp_path), "--generated-at", "2026-01-01T00:00:00Z"]) == 0
    assert VW.main(["--catalog", str(tmp_path / "data" / "catalog.json")]) == 0


def test_bad_audio_key(mini_pwa):
    def f(d):
        for w in d["words"]:
            if w["word"] == "地":
                w["audio_key"] = "地"
    _mutate(mini_pwa, f)
    assert _run(mini_pwa) == 1


def test_bad_pos_and_chars(mini_pwa):
    def f(d):
        d["words"][0]["pos"] = ["noun"]
        d["words"][1]["chars"] = ["x"]
    _mutate(mini_pwa, f)
    assert _run(mini_pwa) == 1


def test_duplicate_entry(mini_pwa):
    def f(d):
        d["words"][1]["entry"] = d["words"][0]["entry"]
    _mutate(mini_pwa, f)
    assert _run(mini_pwa) == 1


def test_ssot_mismatch(mini_pwa, raw_mini):
    def f(d):
        d["words"][0]["levels"] = ["1", "2"]
    _mutate(mini_pwa, f)
    assert _run(mini_pwa, raw_mini) == 1


def test_search_rows_inconsistent(mini_pwa):
    p = mini_pwa / "words" / "search_words.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["rows"][0][2] = "错"
    write_json_atomic(p, d)
    cat = json.loads((mini_pwa / "data" / "catalog.json").read_text(encoding="utf-8"))
    from lib.io import sha12
    cat["search"]["words"]["sha256"] = sha12(p)
    cat["search"]["words"]["bytes"] = p.stat().st_size
    write_json_atomic(mini_pwa / "data" / "catalog.json", cat)
    assert _run(mini_pwa) == 1
