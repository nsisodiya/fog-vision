# Fog Vision

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Live demo](https://img.shields.io/badge/demo-fogvision.in-ffb300)](https://fogvision.in/)

A 100% front-end web app that uses the phone's rear camera and a real-time WebGL filter to help you see a road in dense night fog more clearly. There's no backend, nothing is uploaded and nothing is installed. It's a single `index.html`.

**Live:** https://fogvision.in/ (also https://fog-vision.netlify.app/; hosted on Netlify)

> **Safety:** For a passenger or a dashboard-mounted phone. The driver should not hold or watch the screen. The app only enhances what the camera can already see. It doesn't replace fog lights, low speed or a safe following distance.

## How it works (paper)

A technical report describes the algorithm in detail for expert review, with equations and an image of what each stage does: **[paper/fog-vision-paper.pdf](paper/fog-vision-paper.pdf)** (also at https://fogvision.in/paper/fog-vision-paper.pdf). It uses seven real fog photographs ([credits](paper/photos/CREDITS.md)) as examples. It contains no performance evaluation, and the system has not yet been tested on fog video. Reviews are welcome as GitHub issues.

## Usage

1. Open the page over HTTPS on your phone and tap **Start camera**. iOS needs this tap before it allows the camera. You can also pick **test with a photo** to run the same pipeline on an image.
2. Choose a preset: **Light fog**, **Dense fog** (default), **Lane assist**, **Night boost**, **Cartoon** or **Off**.
3. **Compare** shows the raw frame to the left of a split line. Drag the line to move it.
4. **Tune** opens sliders for every parameter. Settings are saved in `localStorage`.
5. **Fullscreen** also tries to lock the screen to landscape. Tap the picture to hide or show the controls.

The screen stays awake while the app runs (Screen Wake Lock, re-acquired when the tab becomes visible again).

## Compatibility

WebGL1 and GLSL ES 1.0 with RGBA8 textures only: no float textures and no extensions. It runs on practically any phone GPU. Processing is capped at 1280 px on the long side, and buffers are reallocated when the video size changes, for example when you rotate the phone.

## GPU pipeline (every `requestAnimationFrame`)

Each camera frame is uploaded with `UNPACK_FLIP_Y_WEBGL = true`.

1. **Temporal denoise.** `acc = mix(prevAcc, frame, 1 - nr)` between two full-resolution ping-pong FBOs. Sensor noise averages out over several frames, which matters most at night.
2. **Local statistics at 1/8 resolution.** 16 bilinear taps cover each 8×8 block.
   - R = mean of `min(r,g,b)`. This is a local *dark channel* that estimates haze thickness.
   - G = mean luminance `(0.299, 0.587, 0.114)`.
   - The result is blurred with a separable 9-tap Gaussian (weights 0.2270270, 0.3162162 at 1.3846 and 0.0702703 at 3.2308), H+V applied twice.
3. **Local contrast at 1/8 resolution.** Mean `|lum − blurredMean| × 4`, blurred the same way. Mean absolute deviation is used rather than variance because `mean(l²) − mean(l)²` loses most of its precision in 8-bit textures. The ×4 keeps small values above quantisation.
4. **Airlight A.** Every 6 frames the small mean texture is read back with `readPixels`, and the 99.5th percentile of G becomes the estimate. Then `A = max(0.25, est)` is smoothed with `A = 0.8·A + 0.2·est`.
5. **Final shader**
   - Optional spatial denoise: `I = mix(c, avg of 8 neighbours at 1–2 texels, dn·0.7)`.
   - Work is done on luminance: `Y = lum(I)`, `chroma = clamp(I / max(Y, 0.02), 0, 2)`.
   - Dehaze uses the atmospheric scattering model: `t = clamp(1 − ω·dark/A, 0.12, 1)`, `J = (Y−A)/t + A`. The local mean and deviation are dehazed the same way (`mJ`, `dJ = dev/t`).
   - `lit = smoothstep(0.025, 0.12, mean)` keeps near-black sky noise from being amplified.
   - Adaptive local contrast: `g = mix(1, clamp(0.075/(dJ+0.004), 1, cgain), lit)`. Low-contrast areas get up to `cgain`×. The local mean is pulled toward mid-grey (`mOut = mix(mJ, 0.42, flat·lit)`) and `Yo = mOut + (J − mJ)·g`.
   - Colour is restored with `K = Yo · mix(1, chroma, 0.45·(1 − mono))`.
   - Tone: `K = pow(clamp(K·expo, 0, 1), gam)`.
   - Lane highlight: Sobel on luminance at 1.5-texel offsets, scaled by `g`. `e = smoothstep(0.16, 0.45, mag)·lit` blends toward amber `(1, 0.82, 0.15)` by `edge`.
   - Compare mode draws the raw frame left of the split, with a thin white line at the split.

## Cartoon mode (image abstraction)

When `toon = 1`, the dehazed image from step 5 is rendered to an offscreen buffer instead of the screen, then:

1. **Half-resolution copy** for speed.
2. **Structure tensor.** Sobel gradients are stored as `E, F, G` (unit direction × √magnitude so they survive 8-bit storage), then Gaussian-blurred. Its major eigenvector gives the local edge direction, and its minor eigenvector the edge-tangent flow.
3. **Flow-aligned bilateral filter**, 3 iterations of a 1-D pass across the edge and then along it. The range sigma is `0.03 + 0.22·abst`. Noise and texture are flattened away while real edges stay sharp, and edges are smoothed *along* their own direction, which straightens them.
4. **Outlines and lanes.** A difference of Gaussians across the edge (σ 1 vs 1.6) finds outlines. A two-width bright-ridge test (`min(L − L(+w·n), L − L(−w·n))` at w = 2.5 and 6 texels) finds thin bright stripes such as lane paint.
5. **Flow line integral** (8 steps each way along the tangent field, σ = 3). Broken edge fragments join into long, continuous strokes.
6. **Cel shading.** Luminance is quantised to `levels` soft-edged bands and colour comes back from chroma (×0.85 saturation). Outlines are inked dark (`ink`) and lane ridges are painted amber (`edge`). Compare mode works the same way.

The result: roads become flat and smooth, lane markings become clean continuous lines, and vehicles become flat shaded shapes with bold outlines. It isn't object detection, so a car is a simplified blob/box shape, not a recognised object.

## Presets

| Preset | ω | cgain | flat | expo | gam | nr | dn | edge | mono |
|---|---|---|---|---|---|---|---|---|---|
| Light fog | .60 | 2.5 | .30 | 1.10 | .95 | .30 | .30 | 0 | 0 |
| Dense fog (default) | .88 | 5 | .55 | 1.25 | .85 | .40 | .55 | 0 | 0 |
| Lane assist | .88 | 6 | .60 | 1.20 | .85 | .45 | .65 | .85 | 1 |
| Night boost | .30 | 3 | .70 | 1.80 | .70 | .50 | .70 | 0 | 0 |
| Cartoon | .88 | 4 | .60 | 1.20 | .85 | .60 | .60 | .75 | 0 |
| Off | 0 | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |

Cartoon also sets `toon 1, levels 5, ink .9, abst .55`. The other presets have `toon 0`.

## Privacy

All processing happens on your GPU inside the browser tab. Camera frames never leave the device.

## Author

Built by **Narendra Sisodiya**. If you find it useful, follow me on Instagram: [@narendra_sisodiya_1983](https://www.instagram.com/narendra_sisodiya_1983/)

## Run locally

It's one static file with no build step and no dependencies:

```sh
git clone https://github.com/nsisodiya/fog-vision.git
cd fog-vision
python3 -m http.server 8000   # then open http://localhost:8000
```

Browsers only allow camera access on `https://` or `http://localhost`. To test on a phone, deploy it to any static host (Netlify, GitHub Pages, Cloudflare Pages and so on) or use an HTTPS tunnel.

## Contributing

Issues and pull requests are welcome at https://github.com/nsisodiya/fog-vision. Please keep it a single self-contained `index.html` that runs on WebGL1 with RGBA8 textures, so it keeps working on every phone.

## License

[MIT](LICENSE) © 2026 Narendra Sisodiya. The photographs in `paper/photos`, and figures made from them, have [their own licences](paper/photos/CREDITS.md).
