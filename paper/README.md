# Fog Vision: technical report

**[fog-vision-paper.pdf](fog-vision-paper.pdf)**: *Fog Vision: A Browser-Based, Real-Time Visibility Enhancement Pipeline for Night Fog*.

The report describes the algorithm for expert review: the equations, constants and sampling patterns of every GPU pass, what each stage does to the image, known limitations, and open questions.

**It contains no performance evaluation.** The figures show the real app's output on seven real photographs of fog. They illustrate how it behaves; they do not measure how well it works. It has not been tested on fog video yet.

The photographs have their own licences: see [photos/CREDITS.md](photos/CREDITS.md).

## Rebuild

```sh
bash paper/src/build.sh
```

Requirements: Python 3 with `numpy matplotlib pillow`, Node.js with Playwright's Chromium.

| Script | What it does |
|---|---|
| `photos/` | The input photographs, from Wikimedia Commons, with credits. |
| `src/run_app.js` | Runs the real `index.html` on the photographs, enables the stages one by one, and saves outputs and GPU buffers. |
| `src/figures.py`, `src/ui_shots.js` | Draw the figures and take the UI screenshots. |
| `src/paper.html`, `src/build_pdf.js` | The manuscript (HTML + KaTeX) and the PDF build. |

Generated data goes to `paper/build/`, which is git-ignored.
