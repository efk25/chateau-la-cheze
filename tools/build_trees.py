#!/usr/bin/env python3
"""Arbres : détection des houppiers dans le LiDAR HD (MNH = MNS - MNT).

Chaque sommet local de végétation (> 2,5 m, hors bâtiments BD TOPO) devient un arbre
stylisé : position, hauteur, rayon du houppier, couleur moyenne vue sur l'orthophoto.
Sortie : public/assets/data/trees.json  [[x, z, y_sol, hauteur, rayon, r, g, b], ...]
"""
import json, sys
import numpy as np
from scipy import ndimage
from shapely.geometry import shape
from shapely import contains_xy
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from common import *

RES = CFG["dem_resolution_m"]
mnt = mosaic("mnt", "bil")
mns = mosaic("mns", "bil")
mnh = ndimage.gaussian_filter(np.clip(mns - mnt, 0, 60), 1.2)
n = mnh.shape[0]
xs = (OX - H) + (np.arange(n) + 0.5) * RES
ys = (OY + H) - (np.arange(n) + 0.5) * RES
X, Y = np.meshgrid(xs, ys)

# masque des bâtiments (élargi de 1,5 m) pour ne pas confondre toits et arbres
bmask = np.zeros_like(mnh, bool)
for f in features("bdtopo_batiment.json"):
    g = shape(f["geometry"]).buffer(1.5)
    x0, y0, x1, y1 = g.bounds
    c0, r0 = to_px(x0, y1, RES); c1, r1 = to_px(x1, y0, RES)
    c0, r0 = max(int(c0), 0), max(int(r0), 0)
    c1, r1 = min(int(c1) + 1, n), min(int(r1) + 1, n)
    if c1 > c0 and r1 > r0:
        bmask[r0:r1, c0:c1] |= contains_xy(g, X[r0:r1, c0:c1], Y[r0:r1, c0:c1])
veg = np.where(bmask, 0, mnh)

ortho = mosaic("ortho", "jpg").astype(np.float32)
ores = CFG["ortho_resolution_m"]

# sommets locaux : fenêtre de 5 m, puis espacement minimal selon la hauteur
peaks = (veg == ndimage.maximum_filter(veg, size=int(5 / RES))) & (veg > 2.5)
rr, cc = np.nonzero(peaks)
order = np.argsort(-veg[rr, cc])
taken = np.zeros_like(veg, bool)
trees = []
dirs = [(np.cos(a), np.sin(a)) for a in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
for i in order:
    r, c = rr[i], cc[i]
    if taken[r, c]:
        continue
    h = float(veg[r, c])
    # rayon : distance où la végétation tombe sous 55 % de la hauteur
    rads = []
    for dx, dy in dirs:
        d = 1
        while d < 30:
            y, x = int(r + dy * d), int(c + dx * d)
            if not (0 <= y < n and 0 <= x < n) or veg[y, x] < 0.55 * h:
                break
            d += 1
        rads.append(d * RES)
    rad = float(np.clip(np.median(rads), 1.0, 0.45 * h + 2))
    k = int(rad / RES * 0.9)
    taken[max(r - k, 0):r + k + 1, max(c - k, 0):c + k + 1] = True
    x, y = xs[c], ys[r]
    oc, orow = to_px(x, y, ores)
    q = int(rad / ores * 0.6)
    patch = ortho[max(int(orow) - q, 0):int(orow) + q + 1, max(int(oc) - q, 0):int(oc) + q + 1]
    col = np.median(patch.reshape(-1, 3), axis=0) if patch.size else np.array([60, 90, 50])
    trees.append([round(x - OX, 2), round(-(y - OY), 2), round(float(mnt[r, c]) - CFG["origin_alt"], 2),
                  round(h, 2), round(rad, 2), *[int(v) for v in col]])

# zones sans arbres (orangers en caisse devant la façade sur le parc, déjà modélisés)
import math
CH = json.loads((ROOT / "tools/chateau.json").read_text())
_c, _s = math.cos(math.radians(31)), math.sin(math.radians(31))


def libre(t):
    u, w = t[0] * _c - t[1] * _s, t[0] * _s + t[1] * _c
    return not any(u0 < u < u1 and w0 < w < w1 for u0, u1, w0, w1 in CH.get("decor", {}).get("sans_arbres", []))


trees = [t for t in trees if libre(t)]
out = ROOT / "public/assets/data/trees.json"
out.write_text(json.dumps(trees, separators=(",", ":")))
print(len(trees), "arbres →", out)
