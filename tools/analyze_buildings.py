#!/usr/bin/env python3
"""Prépare la scène des bâtiments pour Blender.

Entrées : tools/chateau.json (volumes du château, modifiables à la main),
          tools/perimetre.json (bâtiments du château dans la BD TOPO),
          BD TOPO (emprises) + LiDAR HD (hauteurs) pour la ferme et les autres bâtiments.
Sorties : data/processed/scene.json         → lu par tools/blender/build_models.py
          public/assets/data/emprises.json  → collisions dans la visite

Repère Blender : x = est, y = nord, z = altitude - origin_alt (m).
"""
import json, math, sys
import numpy as np
from scipy import ndimage
from shapely.geometry import shape, Polygon, box
from shapely import contains_xy
from shapely.affinity import rotate
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from common import *
from jsonfmt import dumps

CH = json.loads((ROOT / "tools/chateau.json").read_text())
PER = json.loads((ROOT / "tools/perimetre.json").read_text())
Z0 = CFG["origin_alt"]
RES = CFG["dem_resolution_m"]
mnt = mosaic("mnt", "bil")
mns = mosaic("mns", "bil")
n = mnt.shape[0]
xs = (OX - H) + (np.arange(n) + 0.5) * RES
ys = (OY + H) - (np.arange(n) + 0.5) * RES

A = math.radians(CH["angle_deg"])
U = (math.cos(A), math.sin(A))
W = (math.sin(A), -math.cos(A))
SOL = CH["sol_alt"] - Z0


def uw2xy(u, w):
    return (round(u * U[0] + w * W[0], 3), round(u * U[1] + w * W[1], 3))


def rect_xy(r):
    u0, u1, w0, w1 = r[:4]
    return [uw2xy(u0, w0), uw2xy(u1, w0), uw2xy(u1, w1), uw2xy(u0, w1)]


def window(poly, pad=0):
    x0, y0, x1, y1 = poly.bounds
    c0, r0 = to_px(x0 - pad, y1 + pad, RES)
    c1, r1 = to_px(x1 + pad, y0 - pad, RES)
    c0, r0, c1, r1 = max(int(c0), 0), max(int(r0), 0), min(int(c1) + 1, n), min(int(r1) + 1, n)
    X, Y = np.meshgrid(xs[c0:c1], ys[r0:r1])
    return (slice(r0, r1), slice(c0, c1)), X, Y


def stats_in(arr, poly, q):
    sl, X, Y = window(poly)
    m = contains_xy(poly, X, Y)
    v = arr[sl][m]
    return float(np.percentile(v, q)) if v.size else None


def base_of(poly):
    """Pied des murs : point bas du terrain sous l'emprise, un peu enterré."""
    lo = stats_in(mnt, poly.buffer(0.5), 2)
    return round(lo - Z0 - 0.3, 2)


scene = {"materiaux": {k: v["couleur"] for k, v in CH["materiaux"].items()}, "chateau": [], "cheminees": [],
         "cloture": None, "autres": []}
emprises = []

# ---------------- château ----------------
chateau_union = []
for p in CH["parties"]:
    walls = rect_xy(p["murs"])
    poly = Polygon([(OX + x, OY + y) for x, y in walls])
    chateau_union.append(poly)
    part = {"id": p["id"], "nom": p["nom"], "murs": walls, "base": base_of(poly), "toit": p["toit"],
            "couverture": p["couverture"]}
    if p["toit"] == "anneaux":
        part["hauteur_murs"] = SOL + p["hauteur_murs"]
        part["anneaux"] = [{"pts": rect_xy(r), "z": round(SOL + r[4], 3)} for r in p["anneaux"]]
    elif p["toit"] == "plat":
        part["hauteur_murs"] = SOL + p["hauteur_murs"]
    elif p["toit"] == "appentis":
        u0, u1, w0, w1 = p["murs"]
        part["hauts"] = [SOL + p["h_u0"], SOL + p["h_u1"], SOL + p["h_u1"], SOL + p["h_u0"]]
    if "avant_corps" in p:
        part["avant_corps"] = rect_xy(p["avant_corps"])
    scene["chateau"].append(part)
    emprises.append({"id": p["id"], "pts": [[x, -y] for x, y in walls]})

# cheminées : bosses étroites au-dessus des toits du château (LiDAR)
union = chateau_union[0]
for q in chateau_union[1:]:
    union = union.union(q)
sl, X, Y = window(union)
inside = contains_xy(union.buffer(-0.6), X, Y)
sub = mns[sl]
opened = ndimage.grey_opening(sub, size=(7, 7))  # efface ce qui fait moins de ~3,5 m
resid = np.where(inside, sub - opened, 0)
lab, k = ndimage.label(resid > 0.9)
for i in range(1, k + 1):
    m = lab == i
    area = m.sum() * RES * RES
    if not (0.75 <= area <= 9) or resid[m].max() < 1.4:
        continue  # trop petit / trop bas : lucarne, épi de faîtage ou bruit
    r, c = np.argwhere(m).mean(axis=0)
    top = float(sub[m].max())
    x, y = X[int(r), int(c)] - OX, Y[int(r), int(c)] - OY
    side = max(0.8, min(2.2, math.sqrt(area) * 0.9))
    scene["cheminees"].append({"x": round(float(x), 2), "y": round(float(y), 2), "z_haut": round(top - Z0, 2),
                               "z_bas": round(float(opened[m].min()) - Z0 - 1.0, 2), "l": round(side, 2),
                               "angle": CH["angle_deg"]})
print(len(scene["cheminees"]), "cheminées détectées")

c = CH["cloture_cour"]
a, b = uw2xy(*c["de"]), uw2xy(*c["a"])
pa, pb = Polygon([(OX + a[0], OY + a[1]), (OX + b[0], OY + b[1]), (OX + b[0] + 0.1, OY + b[1] + 0.1)]), None
scene["cloture"] = {"de": a, "a": b, "nb_piliers": c["nb_piliers"], "portail": c.get("portail_largeur", 0),
                    "base": round(stats_in(mnt, Polygon([(OX + a[0], OY + a[1]), (OX + b[0], OY + b[1]),
                                                         (OX + b[0] + 1, OY + b[1] - 1), (OX + a[0] + 1, OY + a[1] - 1)]), 50) - Z0, 2)}
L = math.dist(a, b)
gap = c.get("portail_largeur", 0) / L
for t0, t1 in ((0, 0.5 - gap / 2), (0.5 + gap / 2, 1)):
    p0 = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
    p1 = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
    e = [p0, p1, (p1[0] + 0.3 * W[0], p1[1] + 0.3 * W[1]), (p0[0] + 0.3 * W[0], p0[1] + 0.3 * W[1])]
    emprises.append({"id": "cloture", "pts": [[x, -y] for x, y in e]})

# ---------------- abords (puits…) ----------------
scene["abords"] = []
for ab in CH.get("abords", []):
    x, y = ab["x_est"], ab["y_nord"]
    disk = Polygon([(OX + x + ab["diametre"] / 2 * math.cos(t), OY + y + ab["diametre"] / 2 * math.sin(t))
                    for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)])
    scene["abords"].append({**ab, "base": round(stats_in(mnt, disk.buffer(0.5), 50) - Z0, 2)})
    emprises.append({"id": ab["id"], "pts": [[round(px - OX, 2), round(-(py - OY), 2)] for px, py in list(disk.exterior.coords)[:-1]]})

# ---------------- autres bâtiments (ferme, village) : volumes simples ----------------
ids_chateau = set(PER["chateau"])
lim = box(OX - H + 5, OY - H + 5, OX + H - 5, OY + H - 5)
for f in features("bdtopo_batiment.json"):
    pr = f["properties"]
    if pr["cleabs"] in ids_chateau:
        continue
    g = shape(f["geometry"])
    g = g.geoms[0] if g.geom_type == "MultiPolygon" else g
    g = Polygon([(x, y) for x, y, *_ in g.exterior.coords]).simplify(0.3)
    if g.area < 6 or not lim.contains(g):
        continue
    base = base_of(g)
    sol = (pr.get("altitude_minimale_sol") or (stats_in(mnt, g, 50))) - Z0
    inner = g.buffer(-0.6) if g.buffer(-0.6).area > 2 else g
    top = stats_in(mns, inner, 92) - Z0
    eave = (pr.get("altitude_minimale_toit") - Z0) if pr.get("altitude_minimale_toit") else (sol + pr["hauteur"] if pr.get("hauteur") else None)
    if eave is None or eave > top:
        eave = sol + max(2.2, (top - sol) * 0.6)
    eave = max(eave, sol + 2.0)
    mrr = g.minimum_rotated_rectangle
    pts = [(x - OX, y - OY) for x, y in g.exterior.coords][:-1]
    item = {"id": pr["cleabs"], "pts": [[round(x, 2), round(y, 2)] for x, y in pts], "base": base,
            "egout": round(eave, 2), "faite": round(max(top, eave + 0.3), 2)}
    if g.area / mrr.area > 0.88 and top - eave > 0.8:
        rc = [(x - OX, y - OY) for x, y in mrr.exterior.coords][:4]
        item["rect"] = [[round(x, 2), round(y, 2)] for x, y in rc]
        item["toit"] = "deux_pans"
    else:
        item["toit"] = "plat"
        item["faite"] = round(min(top, eave + 1.0) if top > eave else eave, 2)
    scene["autres"].append(item)
    emprises.append({"id": pr["cleabs"], "pts": [[x, -y] for x, y in item["pts"]]})
print(len(scene["autres"]), "autres bâtiments")

out = ROOT / "data/processed"
out.mkdir(parents=True, exist_ok=True)
(out / "scene.json").write_text(dumps(scene) + "\n")
for e in emprises:
    e["pts"] = [[round(a, 2), round(b, 2)] for a, b in e["pts"]]
(ROOT / "public/assets/data/emprises.json").write_text(json.dumps(emprises, separators=(",", ":")))
print("→ data/processed/scene.json, public/assets/data/emprises.json")
