#!/usr/bin/env python3
"""Synthetic night-fog road benchmark for the Fog Vision paper.

Renders a 1280x720 dashboard-camera view of a two-lane road at night, lit only by the
car's own low-beam headlights, then applies a physically motivated fog model:

  * headlight illumination travels out and back through fog  -> object radiance * t^2
  * back-scattered headlight light forms a non-uniform veil   -> A0 * beam(x) * (1 - t)
  * emissive sources (tail lights) travel one way            -> L_e * t, plus a glow halo
  * t = exp(-beta * d), beta = 3.912 / V (Koschmieder, V = meteorological visibility)

followed by a sensor model (lens blur, Poisson-Gaussian noise, sRGB-like gamma, 8-bit).

Outputs (in the directory given as argv[1]):
  clear.png            fog-free, noise-free reference (same lights, same tone curve)
  fog_<level>.png      foggy noisy input (noise realisation 0) for level in light/medium/dense
  fog_<level>_NN.png   NN = 00..11: independent sensor-noise realisations (a static-camera "video")
  depth.npy            per-pixel depth in metres
  masks.npz            lane / adjacent-road masks per depth band, object masks
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

W, H = 1280, 720
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(1983)

# ---------------- camera & geometry ----------------
f = 900.0                 # focal length in pixels
cx, yh = W / 2, 0.42 * H  # principal point x, horizon row
hc = 1.30                 # camera height above the road (m)
FAR = 1000.0

yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
dy = yy - yh
road_px = dy > 0.5
Z = np.full((H, W), FAR)
Z[road_px] = hc * f / dy[road_px]
X = (xx - cx) * Z / f                     # lateral position on the ground plane

depth = np.where(road_px, Z, FAR)
albedo = np.zeros((H, W, 3))
retro = np.zeros((H, W))                  # retro-reflective gain (paint, sign, reflectors)
emis = np.zeros((H, W, 3))                # emissive radiance (tail lights)
lane_mask = np.zeros((H, W), bool)
obj_id = np.zeros((H, W), np.int8)        # 1 car, 2 pedestrian, 3 sign, 4 delineator

# road (India drives on the left: our lane is X in [-3.5, 0])
on_road = road_px & (np.abs(X) < 3.6) & (Z < FAR)
shoulder = road_px & (np.abs(X) >= 3.6) & (np.abs(X) < 9) & (Z < FAR)
verge = road_px & (np.abs(X) >= 9) & (Z < FAR)
tex = ndi.gaussian_filter(rng.standard_normal((H, W)), 0.8)
albedo[on_road] = (0.085 + 0.018 * tex[on_road])[:, None] * np.array([1.0, 1.0, 1.02])
albedo[shoulder] = (0.055 + 0.02 * tex[shoulder])[:, None] * np.array([0.95, 1.0, 0.85])
albedo[verge] = (0.04 + 0.02 * tex[verge])[:, None] * np.array([0.8, 1.0, 0.7])

# lane markings: solid edge lines at |X| = 3.45, dashed centre line (3 m dash, 6 m gap)
edge_line = on_road & (np.abs(np.abs(X) - 3.45) < 0.075)
centre = on_road & (np.abs(X) < 0.06) & (np.mod(Z, 9.0) < 3.0)
paint = edge_line | centre
albedo[paint] = np.array([0.62, 0.62, 0.58])
retro[paint] = 2.2
lane_mask = paint.copy()


def billboard(Xc, Zc, w, h, y0=0.0):
    """Pixel mask of a vertical rectangle of width w, height h (m), base at height y0."""
    x0 = cx + (Xc - w / 2) * f / Zc
    x1 = cx + (Xc + w / 2) * f / Zc
    ybot = yh + (hc - y0) * f / Zc
    ytop = yh + (hc - y0 - h) * f / Zc
    return (xx >= x0) & (xx < x1) & (yy >= ytop) & (yy < ybot) & (depth > Zc)


# roadside delineator posts with reflectors every 20 m on both sides
for Zc in np.arange(12, 140, 20.0):
    for side in (-1, 1):
        m = billboard(side * 4.6, Zc, 0.12, 1.0)
        depth[m] = Zc; albedo[m] = 0.5; retro[m] = 0; obj_id[m] = 4
        r = billboard(side * 4.6, Zc, 0.12, 0.12, y0=0.8)
        depth[r] = Zc; albedo[r] = [0.9, 0.75, 0.2]; retro[r] = 6.0

# road sign (retro-reflective white on green) at the left verge
Zs = 26.0
m = billboard(-5.6, Zs, 0.08, 2.2)
depth[m] = Zs; albedo[m] = 0.3; obj_id[m] = 3
m = billboard(-5.6, Zs, 1.6, 1.0, y0=2.0)
depth[m] = Zs; albedo[m] = [0.05, 0.35, 0.12]; retro[m] = 1.5; obj_id[m] = 3
m2 = billboard(-5.6, Zs, 1.2, 0.12, y0=2.55)
depth[m2] = Zs; albedo[m2] = 0.85; retro[m2] = 4.0

# pedestrian in dark clothes on the right shoulder (a deliberately hard, low-contrast target)
Zp = 22.0
body = billboard(4.1, Zp, 0.45, 1.45)
depth[body] = Zp; albedo[body] = [0.05, 0.05, 0.06]; retro[body] = 0; obj_id[body] = 2
head = billboard(4.1, Zp, 0.22, 0.24, y0=1.45)
depth[head] = Zp; albedo[head] = [0.22, 0.16, 0.13]; retro[head] = 0; obj_id[head] = 2

# car ahead in our lane
Zcar, Xcar = 34.0, -1.75
car = billboard(Xcar, Zcar, 1.8, 1.45)
depth[car] = Zcar; albedo[car] = [0.30, 0.08, 0.07]; retro[car] = 0; obj_id[car] = 1
glass = billboard(Xcar, Zcar, 1.4, 0.4, y0=0.95)
depth[glass] = Zcar; albedo[glass] = [0.03, 0.03, 0.035]
plate = billboard(Xcar, Zcar, 0.5, 0.12, y0=0.35)
depth[plate] = Zcar; albedo[plate] = 0.8; retro[plate] = 3.0
for s in (-1, 1):
    tl = billboard(Xcar + s * 0.72, Zcar, 0.22, 0.14, y0=0.75)
    depth[tl] = Zcar; emis[tl] = [3.0, 0.25, 0.12]; albedo[tl] = [0.5, 0.05, 0.05]
tyres = billboard(Xcar, Zcar, 1.7, 0.25)
depth[tyres & car] = Zcar
albedo[tyres & car] = 0.03

# ---------------- illumination (low-beam headlights at the camera) ----------------
ang_x = (xx - cx) / f
ang_y = (yy - yh) / f                      # +ve = below the horizon
# low beam: wide horizontally, sharp cut-off just above the horizon, biased to the left verge
beam = np.exp(-((ang_x + 0.03) / 0.42) ** 2) * (1 / (1 + np.exp(-(ang_y + 0.004) / 0.006)))
beam = np.clip(beam, 0, 1)
d = np.minimum(depth, 300.0)
E = beam * 20.0 / (d ** 2 + 4.0)           # inverse square with a soft near limit
E += 0.0025                                # faint moonlight / sky glow
radiance = albedo * (E * (1 + retro))[..., None] + emis


def tone(lin):
    """Camera tone curve: exposure, soft shoulder, gamma 1/2.2."""
    x = lin * 3.2
    x = x / (1 + 0.35 * x)
    return np.clip(x, 0, 1) ** (1 / 2.2)


def lens(img, s=0.7):
    return np.stack([ndi.gaussian_filter(img[..., c], s) for c in range(3)], -1)


clear = tone(lens(radiance))
Image.fromarray((clear * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, "clear.png"))

LEVELS = {"light": 150.0, "medium": 60.0, "dense": 30.0}   # visibility V in metres
for name, V in LEVELS.items():
    beta = 3.912 / V
    t = np.exp(-beta * np.minimum(depth, FAR))
    # object light: headlight out-and-back (t^2) for reflected light, one-way (t) for emission
    reflected = albedo * (E * (1 + retro))[..., None]
    L = reflected * (t ** 2)[..., None] + emis * t[..., None]
    # back-scatter veil from our own headlights: bright low-centre, fades with angle
    veil_shape = np.exp(-((ang_x + 0.03) / 0.55) ** 2) * np.exp(-np.maximum(-ang_y, 0) / 0.12)
    veil_shape *= 0.55 + 0.45 * np.clip(ang_y / 0.35 + 0.5, 0, 1)
    A0 = 0.055 * (1 - np.exp(-beta * 40))  # thicker fog -> brighter veil
    L += (A0 * veil_shape * (1 - t))[..., None] * np.array([1.0, 0.98, 0.93])
    # glow halo around emissive sources (forward scattering), stronger in thicker fog
    halo = np.stack([ndi.gaussian_filter(emis[..., c], 18) for c in range(3)], -1)
    L += halo * (1.4 * (1 - np.exp(-beta * Zcar)))
    L = lens(L)
    Image.fromarray((tone(L) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, f"fog_nonoise_{name}.png"))
    # sensor: Poisson-Gaussian noise in linear exposure units, then tone curve + 8-bit
    lin0 = L * 3.2
    sigma = np.sqrt(np.maximum(lin0, 0) * 0.0009 + 0.006 ** 2)
    for k in range(12):
        lin = lin0 + rng.standard_normal(lin0.shape) * sigma
        img = tone(np.maximum(lin, 0) / 3.2)
        im = Image.fromarray((img * 255 + 0.5).astype(np.uint8))
        im.save(os.path.join(OUT, f"fog_{name}_{k:02d}.png"))
        if k == 0:
            im.save(os.path.join(OUT, f"fog_{name}.png"))

np.save(os.path.join(OUT, "depth.npy"), depth.astype(np.float32))

# ---------------- evaluation masks ----------------
# "road next to lane": pixels on the asphalt within ~0.5 m laterally of any marking, same depth band
# a ring 5..10 px from the paint, so outlines/halos drawn right at the marking edge are not counted as "road"
near_paint = (ndi.binary_dilation(lane_mask, iterations=10) & ~ndi.binary_dilation(lane_mask, iterations=5)
              & on_road & (obj_id == 0))
bands = {"near": (5, 15), "mid": (15, 35), "far": (35, 80)}
masks = {}
for b, (z0, z1) in bands.items():
    inb = (Z >= z0) & (Z < z1) & road_px & (obj_id == 0)
    masks[f"lane_{b}"] = lane_mask & inb
    masks[f"road_{b}"] = near_paint & inb
masks["car"] = obj_id == 1
masks["ped"] = obj_id == 2
masks["sign"] = obj_id == 3
# pedestrian surround: shoulder pixels around the body at similar depth
ped = obj_id == 2
masks["ped_bg"] = ndi.binary_dilation(ped, iterations=10) & ~ndi.binary_dilation(ped, iterations=3)
masks["flat_road"] = on_road & ~ndi.binary_dilation(lane_mask, iterations=6) & (Z > 8) & (Z < 20) & (obj_id == 0)
masks["sky"] = (yy < yh - 40) & (depth >= FAR)
np.savez_compressed(os.path.join(OUT, "masks.npz"), **masks)
print("wrote", OUT, {k: int(v.sum()) for k, v in masks.items()})
