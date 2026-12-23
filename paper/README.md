# Fog Vision: technical report

**[fog-vision-paper.pdf](fog-vision-paper.pdf)**: *Fog Vision: Real-Time Client-Side Visibility Enhancement for Night Fog on Commodity Phone GPUs*.

The report covers how the system works, with the full maths of every GPU pass, a cost model, and an evaluation on a synthetic night-fog benchmark. That evaluation runs the real `index.html` and compares it with CLAHE and the dark channel prior.

## Rebuild

Every figure, table and number in the PDF is regenerated from the code:

```sh
bash paper/src/build.sh
```

Requirements: Python 3 with `numpy scipy matplotlib pillow opencv-python-headless`, and Node.js with Playwright's Chromium.

| Script | What it does |
|---|---|
| `src/gen_scene.py` | Renders the synthetic benchmark: a night road lit by low-beam headlights, with fog at V = 150/60/30 m (two-way attenuation, a headlight back-scatter veil, glow) and a sensor model, plus a fog-free reference, depth and masks. |
| `src/run_app.js` | Runs the real app in headless Chromium, plays 12 noise realisations per level as a video, captures every preset, and dumps the intermediate GPU buffers through `window.__fog.read()`. |
| `src/metrics.py` | Runs the baselines (HE, CLAHE, dark channel prior with guided filter) and computes lane/pedestrian/car CNR, noise and edge P/R/F1. Writes `build/eval/results.json`. |
| `src/figures.py`, `src/ui_shots.js` | Draw all figures and take the UI screenshots. |
| `src/paper.html`, `src/build_pdf.js` | The manuscript (HTML + KaTeX). The build fills in tables and numbers from `results.json` and prints to A4 PDF with Chromium. |

Generated data goes to `paper/build/`, which is git-ignored.
