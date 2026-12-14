"""Fonctions partagées : lecture des données IGN brutes, repère local.

Repère local (identique dans Three.js) :
  x = est (m), z = -nord (m), y = altitude - origin_alt (m)
  Origine = CFG["origin_l93"] (cœur du château).
"""
import json, pathlib
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "tools/config.json").read_text())
RAW = ROOT / "data/raw"
OX, OY = CFG["origin_l93"]
H = CFG["terrain_half_size_m"]
Image.MAX_IMAGE_PIXELS = None


def mosaic(name, ext):
    meta = json.loads((RAW / f"{name}.json").read_text())
    k, px = meta["tiles"], meta["px"]
    rows = []
    for j in range(k):
        cols = []
        for i in range(k):
            f = RAW / f"{name}_{i}_{j}.{ext}"
            if ext == "bil":
                cols.append(np.fromfile(f, dtype="<f4").reshape(px, px))
            else:
                cols.append(np.asarray(Image.open(f).convert("RGB")))
        rows.append(np.concatenate(cols, axis=1))
    return np.concatenate(rows, axis=0)  # ligne 0 = nord


def to_px(x, y, res):
    """Lambert-93 -> (col, ligne) dans une mosaïque de résolution res."""
    return (x - (OX - H)) / res, ((OY + H) - y) / res


def features(name):
    return json.loads((RAW / name).read_text())["features"]
