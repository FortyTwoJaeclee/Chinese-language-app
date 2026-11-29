#!/usr/bin/env bash
# Local end-to-end build (Slice A): sources → ETL → words → audio → catalog → tests → verifiers.
#   ./run_all.sh               # audio: native copies only (--no-tts)
#   ./run_all.sh --with-audio  # audio: native copies + edge-tts for everything missing
set -euo pipefail
cd "$(dirname "$0")"

WITH_AUDIO=0
for arg in "$@"; do
  case "$arg" in
    --with-audio) WITH_AUDIO=1 ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done

echo "=== [1/9] Python venv & dependencies ==="
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
PY=.venv/bin/python
"$PY" -m pip install -q -r requirements-dev.txt

echo "=== [2/9] Sources (verify lock, else fetch) ==="
if ! "$PY" scripts/fetch_sources.py --verify-only; then
  "$PY" scripts/fetch_sources.py
fi

echo "=== [3/9] Recover published translations ==="
"$PY" scripts/extract_existing_ko.py --catalog pwa/data/catalog.json --out-dir dist/published

echo "=== [4/9] Hanzi ETL build + split ==="
shopt -s nullglob
KO_LOC=(dist/published/hanzi.json dist/ko_loc_*.json)
"$PY" scripts/etl_pipeline.py build --data-dir raw_data --ko-loc "${KO_LOC[@]}" --out dist/master_all.json
"$PY" scripts/etl_pipeline.py split --master dist/master_all.json --pwa-dir pwa --require-complete

echo "=== [5/9] Words build + split ==="
WORD_LOC=(dist/published/words.json)
if [ -f dist/words_ko_loc.json ]; then WORD_LOC+=(dist/words_ko_loc.json); fi
"$PY" scripts/build_words.py build --data-dir raw_data --ko-loc "${WORD_LOC[@]}" --out dist/words_master.json
"$PY" scripts/build_words.py split --master dist/words_master.json --pwa-dir pwa --require-complete

echo "=== [6/9] Audio ==="
if [ "$WITH_AUDIO" = 1 ]; then
  "$PY" scripts/generate_missing_audio.py --pwa-dir pwa --data-dir raw_data --keys-from pwa
else
  "$PY" scripts/generate_missing_audio.py --pwa-dir pwa --data-dir raw_data --keys-from pwa --no-tts
fi

echo "=== [7/9] Catalog + search indexes ==="
"$PY" scripts/build_catalog.py --pwa-dir pwa

echo "=== [8/9] Unit tests ==="
"$PY" -m pytest -q
node --test tests/js/*.test.mjs

echo "=== [9/9] Verifiers ==="
"$PY" scripts/verify_master.py --catalog pwa/data/catalog.json --data-dir raw_data --expect-complete
"$PY" scripts/verify_words.py --catalog pwa/data/catalog.json --data-dir raw_data --expect-complete
"$PY" scripts/verify_pwa.py pwa --expect-complete

echo "=== Complete ==="
