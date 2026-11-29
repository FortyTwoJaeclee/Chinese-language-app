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

echo "=== [3/9] Extract existing HSK 1-6 Korean localization ==="
if [ ! -f dist/ko_loc_level1.json ]; then
  "$PY" scripts/extract_existing_ko.py --git-rev 93b7d07 --in-dir pwa/data --out-dir dist
fi

echo "=== [4/9] Hanzi ETL build + split ==="
shopt -s nullglob
KO_LOC=(dist/ko_loc_*.json)
"$PY" scripts/etl_pipeline.py build --data-dir raw_data --ko-loc "${KO_LOC[@]}" --out dist/master_all.json
"$PY" scripts/etl_pipeline.py split --master dist/master_all.json --pwa-dir pwa

echo "=== [5/9] Words build + split ==="
if [ -f dist/words_ko_loc.json ]; then
  "$PY" scripts/build_words.py build --data-dir raw_data --ko-loc dist/words_ko_loc.json --out dist/words_master.json
else
  "$PY" scripts/build_words.py build --data-dir raw_data --out dist/words_master.json
fi
"$PY" scripts/build_words.py split --master dist/words_master.json --pwa-dir pwa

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

echo "=== [9/9] Verifiers ==="
"$PY" scripts/verify_master.py --catalog pwa/data/catalog.json --data-dir raw_data
"$PY" scripts/verify_words.py --catalog pwa/data/catalog.json --data-dir raw_data
"$PY" scripts/verify_pwa.py pwa

echo "=== Complete ==="
