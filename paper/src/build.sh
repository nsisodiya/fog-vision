#!/usr/bin/env bash
# Rebuilds the Fog Vision technical report from scratch:
#   real photographs (paper/photos) -> real app captures -> figures -> PDF
# Run from anywhere:  bash paper/src/build.sh
set -euo pipefail
PAPER="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$PAPER/.." && pwd)"
B="$PAPER/build"
mkdir -p "$B/fig"
cd "$PAPER"
[ -d node_modules ] || npm install --no-audit --no-fund
node src/run_app.js "$ROOT" "$PAPER/photos" "$B/app"
python3 src/figures.py "$B"
node src/ui_shots.js "$ROOT" "$PAPER/photos" "$B/fig"
node src/build_pdf.js "$PAPER" "$PAPER/fog-vision-paper.pdf"
