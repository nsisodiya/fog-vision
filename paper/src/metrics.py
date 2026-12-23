#!/usr/bin/env python3
"""Baselines + quantitative evaluation for the Fog Vision paper.

Usage: metrics.py <benchDir> <appDir> <outDir>
Writes <outDir>/results.json and baseline outputs <outDir>/base_<level>_<method>.png
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

BENCH, APP, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
LEVELS = ["light", "medium", "dense"]
masks = dict(np.load(os.path.join(BENCH, "masks.npz")))


def load(p):
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.float64) / 255.0


def save(a, p):
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(p)


def lum(a):
    return a @ np.array([0.299, 0.587, 0.114])


# ---------------- temporal pre-filter shared by the baselines ----------------
def ema_input(level, nr=0.40, frames=48):
    """Steady state of acc = mix(acc, frame, 1-nr) over the cycling noise realisations,
    i.e. exactly the temporal filter Fog Vision's Dense preset applies before its spatial stages."""
    fr = [load(os.path.join(BENCH, f"fog_{level}_{k:02d}.png")) for k in range(12)]
    acc = fr[0].copy()
    for n in range(1, frames):
        acc = acc * nr + fr[n % 12] * (1 - nr)
    return acc


# ---------------- baselines ----------------
def global_he(img):
    y = lum(img)
    hist, bins = np.histogram(y, 256, (0, 1))
    cdf = np.cumsum(hist).astype(np.float64)
    cdf = (cdf - cdf.min()) / (cdf.max() - cdf.min())
    y2 = np.interp(y, bins[:-1], cdf)
    return np.clip(img * (y2 / np.maximum(y, 1e-3))[..., None], 0, 1)


def clahe(img):
    lab = cv2.cvtColor((img * 255).astype(np.uint8), cv2.COLOR_RGB2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB).astype(np.float64) / 255.0


def guided_filter(I, p, r, eps):
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))
    mI, mp = box(I), box(p)
    a = (box(I * p) - mI * mp) / (box(I * I) - mI * mI + eps)
    b = mp - a * mI
    return box(a) * I + box(b)


def dcp(img, patch=15, omega=0.95, t0=0.1):
    """He, Sun & Tang (CVPR 2009 / TPAMI 2011) with guided-filter refinement (He et al., ECCV 2010)."""
    dark = ndi.minimum_filter(img.min(axis=2), size=patch)
    n = max(1, int(dark.size * 0.001))
    idx = np.argsort(dark.ravel())[-n:]
    A = img.reshape(-1, 3)[idx].mean(axis=0)
    t = 1 - omega * ndi.minimum_filter((img / A).min(axis=2), size=patch)
    t = guided_filter(lum(img).astype(np.float32), t.astype(np.float32), 30, 1e-3)
    t = np.maximum(t, t0)[..., None]
    return np.clip((img - A) / t + A, 0, 1)


# ---------------- metrics ----------------
ROI_TOP = 230  # rows above this are sky; edges are evaluated on the road scene below it


def edges(y, tau=0.03):
    g = ndi.gaussian_filter(y, 1.0)
    mag = np.hypot(ndi.sobel(g, 1), ndi.sobel(g, 0)) / 4.0
    e = mag > tau
    e[:ROI_TOP] = False
    e[:, :4] = e[:, -4:] = False
    e[-4:] = False
    return e


REF = lum(load(os.path.join(BENCH, "clear.png")))
E_REF = edges(REF)


def edge_f1(y):
    e = edges(y)
    ref_d = ndi.binary_dilation(E_REF, iterations=2)
    out_d = ndi.binary_dilation(e, iterations=2)
    p = (e & ref_d).sum() / max(e.sum(), 1)
    r = (E_REF & out_d).sum() / max(E_REF.sum(), 1)
    return 2 * p * r / max(p + r, 1e-9), p, r


def cnr(y, fg, bg):
    return float((y[fg].mean() - y[bg].mean()) / max(y[bg].std(), 1e-4))


def evaluate(img):
    y = lum(img)
    res = {}
    for b in ("near", "mid", "far"):
        res[f"lane_cnr_{b}"] = cnr(y, masks[f"lane_{b}"], masks[f"road_{b}"])
        mu_r = y[masks[f"road_{b}"]].mean()
        res[f"lane_weber_{b}"] = float((y[masks[f"lane_{b}"]].mean() - mu_r) / max(mu_r, 1e-3))
    res["ped_cnr"] = abs(cnr(y, masks["ped"], masks["ped_bg"]))
    car_bg = ndi.binary_dilation(masks["car"], iterations=12) & ~ndi.binary_dilation(masks["car"], iterations=3)
    res["car_cnr"] = abs(cnr(y, masks["car"], car_bg))
    hp = y - ndi.gaussian_filter(y, 4)
    res["noise_road"] = float(hp[masks["flat_road"]].std())
    res["noise_sky"] = float(hp[masks["sky"]].std())
    f1, p, r = edge_f1(y)
    res.update(edge_f1=float(f1), edge_p=float(p), edge_r=float(r))
    return res


METHODS = {
    "Input": None, "HE": global_he, "CLAHE": clahe, "DCP": dcp,
}
APP_PRESETS = {"FV Light": "light", "FV Dense": "dense", "FV Lane": "lane", "FV Night": "night", "FV Cartoon": "toon"}

results = {}
for level in LEVELS:
    results[level] = {}
    single = load(os.path.join(BENCH, f"fog_{level}.png"))
    results[level]["Input (1 frame)"] = evaluate(single)
    ema = ema_input(level)
    save(ema, os.path.join(OUT, f"base_{level}_ema.png"))
    for name, fn in METHODS.items():
        out = ema if fn is None else fn(ema)
        if fn is not None:
            save(out, os.path.join(OUT, f"base_{level}_{name}.png"))
        results[level][name if fn else "Input (temporal)"] = evaluate(out)
    for name, p in APP_PRESETS.items():
        results[level][name] = evaluate(load(os.path.join(APP, f"{level}_{p}.png")))
    results[level]["Fog-free reference"] = evaluate(load(os.path.join(BENCH, "clear.png")))
    results[level]["_A"] = json.load(open(os.path.join(APP, f"{level}_dense.json")))["A"]

with open(os.path.join(OUT, "results.json"), "w") as fh:
    json.dump(results, fh, indent=1)
import time
_img = load(os.path.join(BENCH, "fog_dense.png"))
_t = time.perf_counter(); dcp(_img); results["_dcp_seconds"] = time.perf_counter() - _t
_t = time.perf_counter(); clahe(_img); results["_clahe_seconds"] = time.perf_counter() - _t

with open(os.path.join(OUT, "results.json"), "w") as fh:
    json.dump(results, fh, indent=1)
print("DCP %.2fs, CLAHE %.3fs per 1280x720 frame (CPU)" % (results["_dcp_seconds"], results["_clahe_seconds"]))
for level in LEVELS:
    print(f"\n== {level} ==  {'method':20s} laneCNR(n/m/f)        pedCNR  carCNR  noiseRoad noiseSky  edgeF1 (P/R)")
    for m, r in results[level].items():
        if m.startswith("_"):
            continue
        print(f"   {m:20s} {r['lane_cnr_near']:6.2f} {r['lane_cnr_mid']:6.2f} {r['lane_cnr_far']:6.2f}  "
              f"{r['ped_cnr']:6.2f} {r['car_cnr']:6.2f}  {r['noise_road']:.4f}  {r['noise_sky']:.4f}  "
              f"{r['edge_f1']:.3f} ({r['edge_p']:.2f}/{r['edge_r']:.2f})")
