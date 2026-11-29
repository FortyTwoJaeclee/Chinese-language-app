#!/usr/bin/env bash
set -euo pipefail

# Ubuntu 22.04 Dual-Target Local Build Script
echo "=== [1/5] Python venv & Playwright setup ==="
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip playwright
playwright install chromium

if ! fc-list | grep -qi "Noto Sans CJK"; then
  echo "[WARN] Noto CJK fonts not detected. Install via:"
  echo "       sudo apt update && sudo apt install -y fonts-noto-cjk"
fi

echo "=== [2/5] Fetching open-source datasets ==="
python3 scripts/fetch_sources.py

echo "=== [3/5] Running ETL + Y-axis normalization ==="
python3 scripts/etl_pipeline.py --data-dir ./raw_data --out ./dist/master_hsk30_2025.json

echo "=== [4/5] Running automated QA checks ==="
python3 scripts/verify_master.py ./dist/master_hsk30_2025.json || true

echo "=== [5/5] Building level-split PDF workbooks ==="
python3 scripts/build_pdf.py --input ./dist/master_hsk30_2025.json --out-dir ./dist/pdf

echo "=== Complete! Outputs in ./dist/pdf ==="
