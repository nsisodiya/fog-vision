#!/usr/bin/env bash
# Rebuilds the Fog Vision technical report from scratch:
#   benchmark -> real app runs -> baselines/metrics -> figures -> PDF
# Run from anywhere:  bash paper/src/build.sh
set -euo pipefail
PAPER="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$PAPER/.." && pwd)"
B="$PAPER/build"
mkdir -p "$B/fig"
cd "$PAPER"
[ -d node_modules ] || npm install --no-audit --no-fund
python3 src/gen_scene.py "$B/bench"
node src/run_app.js "$ROOT" "$B/bench" "$B/app"
python3 src/metrics.py "$B/bench" "$B/app" "$B/eval"
python3 src/figures.py "$B"
node src/ui_shots.js "$ROOT" "$B/bench" "$B/fig"
node src/build_pdf.js "$PAPER" "$PAPER/fog-vision-paper.pdf"
