#!/usr/bin/env python3
"""Figures for the Fog Vision paper. Usage: figures.py <buildDir>"""
import colorsys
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
BENCH, APP, EVAL, FIG = (os.path.join(B, d) for d in ("bench", "app", "eval", "fig"))
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150, "savefig.dpi": 220,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
})
AMBER = "#e69a00"
INK = "#20242c"


def img(p):
    return np.asarray(Image.open(p).convert("RGB"))


def buf(level, preset, name):
    meta = json.load(open(os.path.join(APP, f"buf_{level}_{preset}_{name}.json")))
    a = np.fromfile(os.path.join(APP, f"buf_{level}_{preset}_{name}.bin"), np.uint8)
    a = a.reshape(meta["h"], meta["w"], 4)
    return np.flipud(a).astype(np.float64) / 255.0      # GL rows are bottom-up


def off(ax):
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def label(ax, text):
    ax.text(0.012, 0.975, text, transform=ax.transAxes, va="top", ha="left", fontsize=8,
            color="white", bbox=dict(boxstyle="round,pad=0.25", fc="black", ec="none", alpha=0.72))


# ------------------------------------------------------------------ Fig: benchmark
fig, axs = plt.subplots(2, 3, figsize=(7.2, 2.75), gridspec_kw=dict(wspace=0.03, hspace=0.06))
clear = img(os.path.join(BENCH, "clear.png"))
depth = np.load(os.path.join(BENCH, "depth.npy"))
tiles = [
    (clear, "(a) fog-free reference"),
    (None, "(b) depth (m)"),
    (img(os.path.join(BENCH, "fog_light.png")), "(c) light fog, V = 150 m"),
    (img(os.path.join(BENCH, "fog_medium.png")), "(d) medium fog, V = 60 m"),
    (img(os.path.join(BENCH, "fog_dense.png")), "(e) dense fog, V = 30 m"),
    (None, "(f) evaluation masks"),
]
m = dict(np.load(os.path.join(BENCH, "masks.npz")))
for ax, (im, t) in zip(axs.ravel(), tiles):
    off(ax)
    if t.startswith("(b)"):
        ax.imshow(np.log10(np.clip(depth, 1, 1000)), cmap="magma_r", vmin=0, vmax=3)
    elif t.startswith("(f)"):
        vis = (clear * 0.35).astype(np.uint8).copy()
        for key, col in (("lane_near", (255, 200, 0)), ("lane_mid", (255, 140, 0)), ("lane_far", (255, 60, 0)),
                         ("road_near", (60, 140, 255)), ("road_mid", (40, 90, 220)), ("road_far", (20, 50, 170)),
                         ("ped", (255, 40, 120)), ("ped_bg", (140, 20, 70)), ("car", (40, 230, 120)), ("flat_road", (90, 90, 90))):
            vis[m[key]] = col
        ax.imshow(vis)
    else:
        ax.imshow(im)
    label(ax, t)
# annotate objects on the reference
axr = axs[0, 0]
for key, s, dy in (("car", "car, 34 m", 1), ("sign", "sign, 26 m", -1), ("ped", "pedestrian, 22 m", -1)):
    ys, xs = np.nonzero(m[key])
    x, y, w, h = xs.min(), ys.min(), xs.max() - xs.min(), ys.max() - ys.min()
    axr.add_patch(Rectangle((x - 5, y - 5), w + 10, h + 10, fill=False, ec="#4fd1ff", lw=0.7))
    axr.text(x + w / 2, (y + h + 14) if dy > 0 else (y - 12), s, color="#4fd1ff", fontsize=5.5, ha="center",
             va="top" if dy > 0 else "bottom")
fig.savefig(os.path.join(FIG, "bench.png"))
plt.close(fig)

# ------------------------------------------------------------------ Fig: intermediate maps (real GPU buffers)
P = dict(omega=.88, cgain=5.0, flat=.55)
A = json.load(open(os.path.join(APP, "dense_dense.json")))["A"]
acc = buf("dense", "dense", "accA")[..., :3]
mean = buf("dense", "dense", "mean")
dev = buf("dense", "dense", "dev")[..., 0] / 4.0
dark, mu = mean[..., 0], mean[..., 1]
t = np.clip(1 - P["omega"] * dark / A, 0.12, 1)
dJ = dev / t
lit = np.clip((mu - 0.025) / (0.12 - 0.025), 0, 1); lit = lit * lit * (3 - 2 * lit)
g = 1 + (np.clip(0.075 / (dJ + 0.004), 1, P["cgain"]) - 1) * lit
fig, axs = plt.subplots(2, 3, figsize=(7.2, 2.8), gridspec_kw=dict(wspace=0.3, hspace=0.14))
panels = [
    (acc, None, "(a) temporal accumulator  acc", None),
    (dark, "gray", r"(b) block dark channel  $\bar D$", (0, 0.6)),
    (mu, "gray", r"(c) local mean luminance  $\mu$", (0, 0.6)),
    (dev, "inferno", r"(d) local mean abs. deviation  $\sigma$", (0, 0.03)),
    (t, "viridis", r"(e) transmission  $t$  (A = %.2f)" % A, (0.12, 1)),
    (g, "plasma", r"(f) applied contrast gain  $g$", (1, P["cgain"])),
]
for ax, (a, cmap, ttl, rng) in zip(axs.ravel(), panels):
    off(ax)
    if cmap is None:
        ax.imshow(a, interpolation="bilinear")
    else:
        im = ax.imshow(a, cmap=cmap, vmin=rng[0], vmax=rng[1], interpolation="bilinear")
        cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.015)
        cb.ax.tick_params(labelsize=6, length=2)
        cb.outline.set_visible(False)
    ax.set_title(ttl, fontsize=8, loc="left")
fig.savefig(os.path.join(FIG, "maps.png"))
plt.close(fig)

# ------------------------------------------------------------------ Fig: transfer curves
fig, axs = plt.subplots(1, 4, figsize=(7.2, 1.85), gridspec_kw=dict(wspace=0.42))
d = np.linspace(0, 0.12, 400)
ax = axs[0]
for cg, c in ((2.5, "#7a7a7a"), (5, AMBER), (6, "#b5179e")):
    ax.plot(d, np.clip(0.075 / (d + 0.004), 1, cg), color=c, lw=1.4, label=f"cgain {cg:g}")
ax.plot(d, 0.075 / (d + 0.004), color="k", lw=0.6, ls=":", label=r"$\sigma^*/(\sigma_J+\epsilon)$")
ax.set_ylim(0.8, 7); ax.set_xlabel(r"dehazed local deviation $\sigma_J$"); ax.set_ylabel("gain $g$")
ax.set_title("(a) contrast-gain law", loc="left"); ax.legend(frameon=False, fontsize=6)
ax = axs[1]
mm = np.linspace(0, 0.2, 300)
l = np.clip((mm - 0.025) / 0.095, 0, 1); ax.plot(mm, l * l * (3 - 2 * l), color=AMBER, lw=1.5)
ax.axvspan(0, 0.025, color="0.85"); ax.set_xlabel(r"local mean $\mu$"); ax.set_ylabel(r"lit($\mu$)")
ax.set_title("(b) dark-region gate", loc="left")
ax = axs[2]
x = np.linspace(0, 1, 300)
for name, e, gm, c in (("Light", 1.10, .95, "#7a7a7a"), ("Dense", 1.25, .85, AMBER), ("Night", 1.80, .70, "#b5179e"), ("Off", 1, 1, "k")):
    ax.plot(x, np.clip(x * e, 0, 1) ** gm, color=c, lw=1.3 if name != "Off" else 0.7, ls="-" if name != "Off" else ":", label=name)
ax.set_xlabel("$Y_o$"); ax.set_ylabel("display value"); ax.set_title("(c) tone curves", loc="left")
ax.legend(frameon=False, fontsize=6)
ax = axs[3]
nr = np.linspace(0, 0.95, 300)
ax.plot(nr, np.sqrt((1 - nr) / (1 + nr)), color=AMBER, lw=1.5, label="noise std factor")
ax.set_xlabel("temporal weight $n_r$"); ax.set_ylabel("noise std factor", color=AMBER)
ax2 = ax.twinx(); ax2.spines["right"].set_visible(True); ax2.spines["top"].set_visible(False)
ax2.plot(nr[1:], np.log(0.05) / np.log(nr[1:]), color=INK, lw=1.0, ls="--")
ax2.set_ylabel("frames to 95% settle (dashed)", fontsize=7); ax2.set_ylim(0, 40)
ax.set_title("(d) temporal EMA", loc="left")
for p, c in ((0.30, "#7a7a7a"), (0.40, AMBER), (0.60, "#b5179e")):
    ax.axvline(p, color=c, lw=0.5, ls=":")
fig.savefig(os.path.join(FIG, "curves.png"))
plt.close(fig)


# ------------------------------------------------------------------ Fig: visual comparisons
def compare(level, fname):
    items = [
        (os.path.join(BENCH, f"fog_{level}.png"), "Input (camera frame)"),
        (os.path.join(EVAL, f"base_{level}_CLAHE.png"), "CLAHE [Zuiderveld 94]"),
        (os.path.join(EVAL, f"base_{level}_DCP.png"), "Dark channel prior [He 09]"),
        (os.path.join(APP, f"{level}_light.png"), "Fog Vision: Light fog"),
        (os.path.join(APP, f"{level}_dense.png"), "Fog Vision: Dense fog"),
        (os.path.join(APP, f"{level}_lane.png"), "Fog Vision: Lane assist"),
        (os.path.join(APP, f"{level}_night.png"), "Fog Vision: Night boost"),
        (os.path.join(APP, f"{level}_toon.png"), "Fog Vision: Cartoon"),
    ]
    fig, axs = plt.subplots(4, 2, figsize=(7.2, 8.4), gridspec_kw=dict(wspace=0.02, hspace=0.03))
    for ax, (p, ttl) in zip(axs.ravel(), items):
        a = img(p); off(ax); ax.imshow(a); label(ax, ttl)
        # inset: 3x zoom on the sign / car / pedestrian strip
        y0, y1, x0, x1 = 225, 345, 520, 860
        iw = 0.5
        ins = ax.inset_axes([1 - iw - 0.008, 0.012, iw, iw * (y1 - y0) / (x1 - x0) * 1280 / 720])
        ins.imshow(a[y0:y1, x0:x1], interpolation="nearest"); ins.set_xticks([]); ins.set_yticks([])
        for s in ins.spines.values():
            s.set_edgecolor("#4fd1ff"); s.set_linewidth(0.8)
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#4fd1ff", lw=0.6))
    fig.savefig(os.path.join(FIG, fname))
    plt.close(fig)


compare("medium", "compare_medium.png")
compare("dense", "compare_dense.png")

# ------------------------------------------------------------------ Fig: cartoon stages
st = buf("dense", "toon", "st")
E, F, G = st[..., 0], st[..., 1] * 2 - 1, st[..., 2]
dd = np.sqrt((E - G) ** 2 + 4 * F * F)
l1, l2 = (E + G + dd) / 2, (E + G - dd) / 2
ang = 0.5 * np.arctan2(2 * F, E - G)          # gradient orientation in [-pi/2, pi/2]
aniso = np.where(l1 + l2 > 1e-4, (l1 - l2) / (l1 + l2 + 1e-6), 0)
strength = np.clip((E + G) * 3, 0, 1)
val = np.clip(((E + G) - 0.2) / 0.6, 0, 1) * aniso
hsv = np.stack([(ang / np.pi + 0.5) % 1, np.full_like(ang, 0.85), np.clip(val * 1.3, 0, 1)], -1)
rgb = np.vectorize(colorsys.hsv_to_rgb, otypes=[float, float, float])(hsv[..., 0], hsv[..., 1], hsv[..., 2])
orient = np.stack(rgb, -1)
e1 = buf("dense", "toon", "e1"); e2 = buf("dense", "toon", "e2")
panels = [
    (buf("dense", "toon", "enh")[..., :3], None, "(a) dehazed input to the abstraction stage"),
    (orient, None, "(b) structure tensor: hue = orientation"),
    (buf("dense", "toon", "hA")[..., :3], None, "(c) after 3 flow-aligned bilateral iterations"),
    ((e1[..., 0] - 0.5) / 3.0, "RdBu_r", "(d) DoG across the edge (before flow integration)"),
    ((e2[..., 0] - 0.5) / 3.0, "RdBu_r", "(e) DoG after line-integral along the flow"),
    (e2[..., 1] * 0.5, "magma", "(f) bright-ridge (lane paint) response"),
]
fig, axs = plt.subplots(3, 2, figsize=(7.2, 6.3), gridspec_kw=dict(wspace=0.02, hspace=0.04))
for ax, (a, cmap, ttl) in zip(axs.ravel(), panels):
    off(ax)
    if cmap is None:
        ax.imshow(np.clip(a, 0, 1), interpolation="bilinear")
    elif cmap == "RdBu_r":
        ax.imshow(a, cmap=cmap, vmin=-0.04, vmax=0.04, interpolation="bilinear")
    else:
        ax.imshow(a, cmap=cmap, vmin=0, vmax=0.12, interpolation="bilinear")
    label(ax, ttl)
fig.savefig(os.path.join(FIG, "toon.png"))
plt.close(fig)

# ------------------------------------------------------------------ Fig: metrics
R = json.load(open(os.path.join(EVAL, "results.json")))
methods = ["Input (temporal)", "CLAHE", "DCP", "FV Light", "FV Dense", "FV Lane", "FV Night", "FV Cartoon"]
short = ["Input", "CLAHE", "DCP", "Light", "Dense", "Lane", "Night", "Cartoon"]
cols = ["#9aa0a6", "#5f6368", "#1a73e8", "#f6c26b", AMBER, "#c77700", "#b5179e", "#12b5a5"]
levels = ["light", "medium", "dense"]
metrics = [("lane_cnr_mid", "(a) lane CNR at 15–35 m  (higher is better)"), ("ped_cnr", "(b) pedestrian CNR at 22 m  (higher is better)"),
           ("noise_road", "(c) noise std on flat road  (lower is better)"), ("edge_f1", "(d) edge F1 vs fog-free reference  (higher is better)")]
fig, axs = plt.subplots(2, 2, figsize=(7.2, 4.0), gridspec_kw=dict(wspace=0.18, hspace=0.42))
axs = axs.ravel()
w = 0.105
for ax, (k, ttl) in zip(axs, metrics):
    for i, (mth, c) in enumerate(zip(methods, cols)):
        vals = [R[l][mth][k] for l in levels]
        ax.bar(np.arange(3) + (i - 3.5) * w, vals, w, color=c, label=short[i] if k == "lane_cnr_mid" else None)
    ref = R["dense"]["Fog-free reference"][k]
    if k in ("lane_cnr_mid", "noise_road"):
        ax.axhline(ref, color="k", lw=0.6, ls=":")
    ax.set_xticks(range(3)); ax.set_xticklabels(["light", "medium", "dense"])
    ax.set_title(ttl, fontsize=7.5, loc="left")
    ax.tick_params(labelsize=6.5)
fig.legend(*axs[0].get_legend_handles_labels(), loc="lower center", ncol=8, frameon=False, fontsize=7,
           bbox_to_anchor=(0.5, -0.04))
fig.savefig(os.path.join(FIG, "metrics.png"))
plt.close(fig)
print("figures written to", FIG, sorted(os.listdir(FIG)))
