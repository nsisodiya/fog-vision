# Fog Vision: technical report

**[fog-vision-paper.pdf](fog-vision-paper.pdf)**: *Fog Vision: A Browser-Based, Real-Time Visibility Enhancement Pipeline for Night Fog*.

The report describes the algorithm for expert review: the equations, constants and sampling patterns of every GPU pass, what each stage does to the image, known limitations, and open questions.

**It contains no performance evaluation.** The images come from the real app, but the input is a rendered scene used only for illustration. Nothing has been tested on recorded night-fog footage yet.

## Rebuild

```sh
bash paper/src/build.sh
```

Requirements: Python 3 with `numpy scipy matplotlib pillow`, Node.js with Playwright's Chromium.

| Script | What it does |
|---|---|
| `src/gen_scene.py` | Renders the illustration scene (settings chosen by hand, not calibrated). |
| `src/run_app.js` | Runs the real `index.html` on it, enables the stages one by one, and saves outputs and GPU buffers. |
| `src/figures.py`, `src/ui_shots.js` | Draw the figures and take the UI screenshots. |
| `src/paper.html`, `src/build_pdf.js` | The manuscript (HTML + KaTeX) and the PDF build. |

Generated data goes to `paper/build/`, which is git-ignored.
