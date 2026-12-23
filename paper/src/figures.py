#!/usr/bin/env python3
"""Figures for the Fog Vision report. Usage: figures.py <buildDir>

Images are outputs or intermediate GPU buffers of the real app (captured by run_app.js) on a rendered
illustration scene. Curves are plots of the formulas used in the shaders. Nothing here is a measurement.
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from PIL import Image

B = sys.argv[1]
SCENE, APP, FIG = (os.path.join(B, d) for d in ("scene", "app", "fig"))
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 220,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
})
AMBER, VIOLET, GREY, BLUE = "#e69a00", "#b5179e", "#7a7a7a", "#1a73e8"


def img(p):
    return np.asarray(Image.open(p).convert("RGB"))


def scene(name):
    return img(os.path.join(SCENE, name + ".png"))


def app(name):
    return img(os.path.join(APP, name + ".png"))


def lum(a):
    return (a.astype(np.float64) / 255.0) @ np.array([0.299, 0.587, 0.114])


def buf(name):
    base = os.path.join(APP, f"buf_medium_dense_{name}")
    meta = json.load(open(base + ".json"))
    a = np.fromfile(base + ".bin", np.uint8).reshape(meta["h"], meta["w"], 4)
    return np.flipud(a).astype(np.float64) / 255.0          # GL rows are bottom-up


def off(ax):
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def label(ax, text):
    ax.text(0.012, 0.975, text, transform=ax.transAxes, va="top", ha="left", fontsize=7.5, color="white",
            bbox=dict(boxstyle="round,pad=0.25", fc="black", ec="none", alpha=0.72))


def grid(items, rows, name):
    fig, axs = plt.subplots(rows, 2, figsize=(7.2, 2.06 * rows), gridspec_kw=dict(wspace=0.02, hspace=0.03))
    for ax, (a, ttl) in zip(np.ravel(axs), items):
        off(ax); ax.imshow(a); label(ax, ttl)
    save(fig, name)


def save(fig, name):
    fig.savefig(os.path.join(FIG, name + ".png"))
    plt.close(fig)


# ---------------- illustration scene
m = np.load(os.path.join(SCENE, "masks.npz"))
fig, axs = plt.subplots(1, 3, figsize=(7.2, 1.4), gridspec_kw=dict(wspace=0.03))
for ax, (p, ttl) in zip(axs, [("clear", "(a) no fog"), ("fog_medium", "(b) fog, V = 60 m"), ("fog_dense", "(c) fog, V = 30 m")]):
    off(ax); ax.imshow(scene(p)); label(ax, ttl)
for key, s, below in (("car", "car", True), ("sign", "sign", False), ("ped", "pedestrian", False)):
    ys, xs = np.nonzero(m[key])
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    axs[0].add_patch(Rectangle((x0 - 5, y0 - 5), x1 - x0 + 10, y1 - y0 + 10, fill=False, ec="#4fd1ff", lw=0.7))
    axs[0].text((x0 + x1) / 2, y1 + 14 if below else y0 - 12, s, color="#4fd1ff", fontsize=6, ha="center",
                va="top" if below else "bottom")
save(fig, "scene")

# ---------------- temporal filter: identical crop and identical display stretch
acc = buf("accA")[..., :3]
x0, y0, w, h = 745, 270, 150, 84
crops = [(scene("fog_medium_05").astype(float) / 255, "(a) one camera frame"), (acc, r"(b) accumulator $a$, $n_r=0.40$")]
lo, hi = np.percentile(crops[0][0][y0:y0 + h, x0:x0 + w], [0.5, 99.5])
fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.1), gridspec_kw=dict(wspace=0.03))
for ax, (a, ttl) in zip(axs, crops):
    off(ax); ax.imshow(np.clip((a[y0:y0 + h, x0:x0 + w] - lo) / (hi - lo), 0, 1), interpolation="nearest"); label(ax, ttl)
save(fig, "temporal")

# ---------------- intermediate buffers (b-d stored on the GPU; e, f re-evaluated from them with Eqs. 9-11)
OMEGA, CGAIN = .88, 5.0
air = json.load(open(os.path.join(APP, "medium_dense.json")))["A"]
mean, dev = buf("mean"), buf("dev")[..., 0] / 4.0
dark, mu = mean[..., 0], mean[..., 1]
t = np.clip(1 - OMEGA * dark / air, 0.12, 1)
lit = np.clip((mu - 0.025) / 0.095, 0, 1); lit = lit * lit * (3 - 2 * lit)
g = 1 + (np.clip(0.075 / (dev / t + 0.004), 1, CGAIN) - 1) * lit
fig, axs = plt.subplots(2, 3, figsize=(7.2, 2.85), gridspec_kw=dict(wspace=0.3, hspace=0.14))
for ax, (a, cmap, ttl, r) in zip(axs.ravel(), [
        (acc, None, "(a) accumulator $a$", None), (dark, "gray", r"(b) block dark channel $\bar D$", (0, 0.6)),
        (mu, "gray", r"(c) local mean $\mu$", (0, 0.6)), (dev, "inferno", r"(d) local deviation $\sigma$", (0, 0.03)),
        (t, "viridis", r"(e) transmission $t$", (0.12, 1)), (g, "plasma", r"(f) contrast gain $g$", (1, CGAIN))]):
    off(ax); ax.set_title(ttl, fontsize=8, loc="left")
    if cmap is None:
        ax.imshow(a); continue
    im = ax.imshow(a, cmap=cmap, vmin=r[0], vmax=r[1], interpolation="bilinear")
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.015)
    cb.ax.tick_params(labelsize=6, length=2); cb.outline.set_visible(False)
save(fig, "maps")

# ---------------- transfer functions (formulas only)
fig, axs = plt.subplots(2, 2, figsize=(7.2, 4.1), gridspec_kw=dict(wspace=0.3, hspace=0.55))
ax = axs[0, 0]; d = np.linspace(0, 0.12, 400)
for cg, c in ((2.5, GREY), (3, BLUE), (5, AMBER), (6, VIOLET)):
    ax.plot(d, np.clip(0.075 / (d + 0.004), 1, cg), color=c, lw=1.4, label=f"$c$ = {cg:g}")
ax.set(ylim=(0.8, 6.6), xlabel=r"dehazed local deviation $\sigma_J$", ylabel="gain $g$"); ax.legend(frameon=False, fontsize=7)
ax.set_title(r"(a) contrast gain, Eq. 11 ($\ell=1$)", loc="left")
ax = axs[0, 1]; mm = np.linspace(0, 0.2, 300); l = np.clip((mm - 0.025) / 0.095, 0, 1)
ax.plot(mm, l * l * (3 - 2 * l), color=AMBER, lw=1.5)
ax.set(xlabel=r"local mean $\mu$", ylabel=r"gate $\ell$"); ax.set_title("(b) dark-region gate, Eq. 10", loc="left")
ax = axs[1, 0]; x = np.linspace(0, 1, 300)
for n, e, gm, c in (("Light", 1.10, .95, GREY), ("Dense", 1.25, .85, AMBER), ("Lane", 1.20, .85, BLUE), ("Night", 1.80, .70, VIOLET)):
    ax.plot(x, np.clip(x * e, 0, 1) ** gm, color=c, lw=1.3, label=n)
ax.plot(x, x, "k:", lw=0.7, label="Off")
ax.set(xlabel="input to tone stage", ylabel="display value"); ax.legend(frameon=False, fontsize=7)
ax.set_title("(c) tone curves, Eq. 13", loc="left")
ax = axs[1, 1]; nr = np.linspace(0, 0.95, 300)
ax.plot(nr, np.sqrt((1 - nr) / (1 + nr)), color=AMBER, lw=1.5)
ax.set(xlabel="temporal weight $n_r$", ylabel="noise std. factor", ylim=(0, 1.05))
ax.set_title("(d) temporal filter, theoretical", loc="left")
for p, n, o in ((.30, "Light", (4, 4)), (.40, "Dense", (4, 4)), (.45, "Lane", (-20, -11)), (.50, "Night", (4, 4))):
    v = np.sqrt((1 - p) / (1 + p)); ax.plot([p], [v], "o", color="#20242c", ms=3)
    ax.annotate(n, (p, v), xytext=o, textcoords="offset points", fontsize=6.5)
save(fig, "curves")

# ---------------- stage by stage, presets, and the physical limit
grid([(scene("fog_medium"), "0  camera frame"), (app("medium_s1_temporal"), "1  temporal filter"),
      (app("medium_s2_spatial"), "2  + spatial denoise"), (app("medium_s3_dehaze"), "3  + dehaze"),
      (app("medium_s4_gain"), "4  + local contrast gain"), (app("medium_s5_flatten"), "5  + brightness flattening"),
      (app("medium_s6_tone"), "6  + exposure and gamma (= Dense fog preset)"), (app("medium_lane"), "7  Lane assist preset")], 4, "stages")
grid([(scene("fog_medium"), "camera frame"), (app("medium_light"), "Light fog"), (app("medium_dense"), "Dense fog"),
      (app("medium_night"), "Night boost")], 2, "presets")
grid([(scene("fog_dense"), "camera frame, V = 30 m"), (app("dense_dense"), "Dense fog preset, V = 30 m")], 1, "limit")

# ---------------- scanline
row = 325
fig, axs = plt.subplots(2, 1, figsize=(7.2, 3.2), gridspec_kw=dict(height_ratios=[0.55, 2.2], hspace=0.12))
ax = axs[0]; off(ax); ax.imshow(app("medium_s6_tone")[row - 45:row + 45], aspect="auto"); ax.axhline(45, color="#4fd1ff", lw=0.8)
ax = axs[1]
for n, lab, c in (("s2_spatial", "after denoising", GREY), ("s3_dehaze", "+ dehaze", BLUE),
                  ("s4_gain", "+ contrast gain", VIOLET), ("s6_tone", "final (Dense fog)", AMBER)):
    ax.plot(lum(app("medium_" + n))[row - 4:row + 5].mean(axis=0), color=c, lw=1.0, label=lab)
ax.set(xlim=(380, 900), ylim=(0, 0.65), xlabel="column (px)", ylabel="luminance")
ax.legend(frameon=False, fontsize=7, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.24))
save(fig, "profile")
print("figures:", sorted(os.listdir(FIG)))
