#!/usr/bin/env python3
"""Figures for the Fog Vision report. Usage: figures.py <buildDir>

Images are outputs or intermediate GPU buffers of the real app (captured by run_app.js) on the
real photographs in ../photos. Curves are plots of the formulas used in the shaders. Nothing here is a measurement.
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
APP, FIG = os.path.join(B, "app"), os.path.join(B, "fig")
PHOTOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "photos")
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 220,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
})
AMBER, VIOLET, GREY, BLUE = "#e69a00", "#b5179e", "#7a7a7a", "#1a73e8"


def img(p):
    return np.asarray(Image.open(p).convert("RGB"))


def photo(name):
    return img(os.path.join(PHOTOS, name + ".jpg"))


def app(name):
    return img(os.path.join(APP, name + ".png"))


def lum(a):
    return (a.astype(np.float64) / 255.0) @ np.array([0.299, 0.587, 0.114])


def buf(name):
    base = os.path.join(APP, f"road_east_{name}")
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


def grid(items, cols, name, width=7.2):
    """Tiles of images; each row's height follows its images' aspect ratio."""
    rows = [items[r:r + cols] for r in range(0, len(items), cols)]
    hs = [row[0][0].shape[0] / row[0][0].shape[1] for row in rows]
    fig, axs = plt.subplots(len(rows), cols, figsize=(width, width / cols * sum(hs)), squeeze=False,
                            gridspec_kw=dict(wspace=0.02, hspace=0.03, height_ratios=hs))
    for ax in np.ravel(axs):
        off(ax)
    for ax, (a, ttl) in zip(np.ravel(axs), items):
        ax.imshow(a)
        if ttl:
            label(ax, ttl)
    save(fig, name)


def save(fig, name):
    fig.savefig(os.path.join(FIG, name + ".png"))
    plt.close(fig)


# ---------------- the photographs
def fit(a, ratio=4 / 3):
    """Centre-crop to a common shape, only for the overview figure."""
    h, w = a.shape[:2]
    if w / h > ratio:
        n = int(h * ratio); x = (w - n) // 2; return a[:, x:x + n]
    n = int(w / ratio); y = (h - n) // 2; return a[y:y + n]


NAMES = ["road_east", "road_west", "street_4am", "approaching_car", "headlights", "day_car", "windscreen"]
fig, axs = plt.subplots(2, 4, figsize=(7.2, 2.75), gridspec_kw=dict(wspace=0.02, hspace=0.03))
for ax in axs.ravel():
    off(ax)
for n, (ax, k) in enumerate(zip(axs.ravel(), NAMES), 1):
    ax.imshow(fit(photo(k))); label(ax, f"P{n}")
save(fig, "photos")

# ---------------- intermediate buffers (b-d stored on the GPU; e, f re-evaluated from them with Eqs. 9-11)
OMEGA, CGAIN = .88, 5.0
air = json.load(open(os.path.join(APP, "A.json")))
acc, mean, dev = buf("accA")[..., :3], buf("mean"), buf("dev")[..., 0] / 4.0
dark, mu = mean[..., 0], mean[..., 1]
t = np.clip(1 - OMEGA * dark / air, 0.12, 1)
lit = np.clip((mu - 0.025) / 0.095, 0, 1); lit = lit * lit * (3 - 2 * lit)
g = 1 + (np.clip(0.075 / (dev / t + 0.004), 1, CGAIN) - 1) * lit
fig, axs = plt.subplots(2, 3, figsize=(7.2, 3.75), gridspec_kw=dict(wspace=0.28, hspace=0.12))
for ax, (a, cmap, ttl, r) in zip(axs.ravel(), [
        (acc, None, "(a) accumulator $a$", None), (dark, "gray", r"(b) block dark channel $\bar D$", (0, 0.6)),
        (mu, "gray", r"(c) local mean $\mu$", (0, 0.6)), (dev, "inferno", r"(d) local deviation $\sigma$", (0, 0.08)),
        (t, "viridis", r"(e) transmission $t$", (0.12, 1)), (g, "plasma", r"(f) contrast gain $g$", (1, CGAIN))]):
    off(ax); ax.set_title(ttl, fontsize=8, loc="left")
    im = ax.imshow(a) if cmap is None else ax.imshow(a, cmap=cmap, vmin=r[0], vmax=r[1], interpolation="bilinear")
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.015)
    cb.ax.tick_params(labelsize=6, length=2); cb.outline.set_visible(False)
    if cmap is None:
        cb.ax.set_visible(False)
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

# ---------------- stage by stage, zoom, presets, examples
M = lambda s: app("road_east_" + s)
grid([(photo("road_east"), "0  photograph P1"), (M("s1_dehaze"), "1  denoise + dehaze"), (M("s2_gain"), "2  + local contrast gain"),
      (M("s3_flatten"), "3  + brightness flattening"), (M("dense"), "4  + exposure and gamma (= Dense fog)"), (M("lane"), "5  Lane assist preset")], 2, "stages", 6.6)
Z = np.s_[330:620, 420:1000]
grid([(photo("road_east")[Z], "photograph (detail)"), (M("light")[Z], "Light fog"), (M("dense")[Z], "Dense fog"), (M("night")[Z], "Night boost")], 2, "zoom")
for name, keys in (("night", (2, 3, 4, 5)), ("day", (6, 7))):
    grid([x for n in keys for x in ((photo(NAMES[n - 1]), f"P{n}"), (app(NAMES[n - 1] + "_light"), "Light fog"), (app(NAMES[n - 1] + "_dense"), "Dense fog"))], 3, name)

# ---------------- scanline
row, X0, X1 = 455, 380, 960
fig, axs = plt.subplots(2, 1, figsize=(7.2, 3.3), gridspec_kw=dict(height_ratios=[0.8, 2.2], hspace=0.12))
ax = axs[0]; off(ax); ax.imshow(M("dense")[row - 45:row + 45, X0:X1], aspect="auto", extent=(X0, X1, 90, 0)); ax.axhline(45, color="#4fd1ff", lw=0.8)
ax = axs[1]
for n, lab, c in (("s0_denoise", "after denoising", GREY), ("s1_dehaze", "+ dehaze", BLUE),
                  ("s2_gain", "+ contrast gain", VIOLET), ("dense", "final (Dense fog)", AMBER)):
    ax.plot(np.arange(X0, X1), lum(M(n))[row - 1:row + 2, X0:X1].mean(axis=0), color=c, lw=1.0, label=lab)
ax.set(xlim=(X0, X1), ylim=(0, 1.02), xlabel="column (px)", ylabel="luminance")
ax.legend(frameon=False, fontsize=7, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.24))
save(fig, "profile")
print("figures:", sorted(os.listdir(FIG)))
