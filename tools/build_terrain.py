#!/usr/bin/env python3
"""Terrain : grille d'altitude (LiDAR HD MNT) + texture orthophoto stylisée façon maquette.

Sorties (public/assets/terrain/) :
  height.bin   Float32, grille N×N, ligne 0 = nord, altitude - origin_alt (m)
  terrain.json métadonnées (taille, N)
  terrain.jpg  texture (orthophoto IGN simplifiée : aplats, couleurs adoucies)
"""
import json, sys
import cv2
import numpy as np
from scipy import ndimage
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from common import *

OUT = ROOT / "public/assets/terrain"
OUT.mkdir(parents=True, exist_ok=True)
N = CFG["terrain_grid"]

# --- relief ---------------------------------------------------------------
mnt = mosaic("mnt", "bil")
mnt = ndimage.gaussian_filter(mnt, 1.0)  # gomme le bruit de mesure
src = mnt.shape[0]
coords = np.linspace(0, src - 1, N)
yy, xx = np.meshgrid(coords, coords, indexing="ij")
grid = ndimage.map_coordinates(mnt, [yy, xx], order=1).astype(np.float32) - CFG["origin_alt"]
grid.tofile(OUT / "height.bin")
(OUT / "terrain.json").write_text(json.dumps({"size": 2 * H, "n": N, "min": float(grid.min()), "max": float(grid.max())}))
print("relief", grid.shape, grid.min(), grid.max())

# --- texture maquette ----------------------------------------------------
img = mosaic("ortho", "jpg")
T = CFG["texture_size"]
img = cv2.resize(img, (T, T), interpolation=cv2.INTER_AREA)
bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR).astype(np.float32)
# atténue les ombres portées (arbres, bâtiments) photographiées au sol :
# sur le sol nu (MNH < 0.8 m), on ramène la luminosité vers la moyenne locale du sol.
mnh = mosaic("mns", "bil") - mosaic("mnt", "bil")
ground = cv2.resize((mnh < 0.8).astype(np.float32), (T, T), interpolation=cv2.INTER_AREA) > 0.99
lum = bgr.mean(axis=2) + 1
k = 121
def local_mean(v, m):
    return cv2.blur(v * m, (k, k)) / (cv2.blur(m, (k, k)) + 1e-3)
gm = ground.astype(np.float32)
ratio = lum / (local_mean(lum, gm) + 1)
lit = (ground & (ratio > 0.9)).astype(np.float32)          # sol éclairé
ref = np.stack([local_mean(bgr[..., c], lit) for c in range(3)], axis=2)
w = np.clip((0.92 - ratio) / 0.25, 0, 1) * ground          # force de l'ombre
w = cv2.GaussianBlur(w.astype(np.float32), (0, 0), 3)[..., None]
bgr = bgr * (1 - w) + ref * w * (0.9 + 0.1 * ratio[..., None])
bgr = np.clip(bgr, 0, 255).astype(np.uint8)
# aplats : filtrage "mean shift" (garde les contours, supprime la texture photo)
flat = cv2.pyrMeanShiftFiltering(bgr, sp=6, sr=18)
flat = cv2.bilateralFilter(flat, 7, 30, 7)
hsv = cv2.cvtColor(flat, cv2.COLOR_BGR2HSV).astype(np.float32)
hsv[..., 1] *= 0.80                          # moins saturé
hsv[..., 2] = 40 + hsv[..., 2] * 0.92        # ombres éclaircies (l'éclairage 3D s'en charge)
# légère quantification des teintes = effet peinture de maquette
hsv[..., 2] = np.round(hsv[..., 2] / 6) * 6
out = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)
cv2.imwrite(str(OUT / "terrain.jpg"), out, [cv2.IMWRITE_JPEG_QUALITY, 84])
print("texture", out.shape)
