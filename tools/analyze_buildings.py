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


scene = {"chateau": [], "cheminees": [], "autres": []}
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

def uw_rect_emprise(id_, u0, u1, w0, w1):
    emprises.append({"id": id_, "pts": [[x, -y] for x, y in rect_xy([u0, u1, w0, w1])]})


# grille de la cour : collisions = mur bahut de part et d'autre du portail, piliers
c = CH["cloture_cour"]
gate = sorted(p[0] for p in c["piliers_portail"])
half = max(p[1] for p in c["piliers_portail"]) / 2
cw = c["w"]
uw_rect_emprise("cloture", c["de_u"], gate[0] + half, cw - 0.35, cw + 0.35)
uw_rect_emprise("cloture", gate[1] - half, c["a_u"], cw - 0.35, cw + 0.35)
mid = Polygon([(OX + x, OY + y) for x, y in rect_xy([c["de_u"], c["a_u"], cw - 1, cw + 1])])
scene["cloture_base"] = round(stats_in(mnt, mid, 50) - Z0, 2)

# perron (obstacle) et bases des parties pour le script Blender
for p in CH["parties"]:
    pr = p.get("perron")
    if pr:
        u0, u1, w0, w1 = p["murs"]
        t0, t1 = pr["position"] - pr["largeur"] / 2, pr["position"] + pr["largeur"] / 2
        if pr.get("escalier") == "vers_est":
            t1 += 3.0  # volée de marches le long de la façade
        elif pr.get("escalier", "vers_ouest") == "vers_ouest":
            t0 -= 3.0
        prof = pr["profondeur"] + (2.4 if pr.get("escalier") == "face" else 0)
        if pr["facade"] == "nord":
            uw_rect_emprise("perron", t0, t1, w0 - prof, w0)
        else:
            uw_rect_emprise("perron", t0, t1, w1, w1 + prof)
for u, w in CH.get("decor", {}).get("orangers", []):
    uw_rect_emprise("oranger", u - 0.4, u + 0.4, w - 0.4, w + 0.4)
scene["bases"] = {p["id"]: p["base"] for p in scene["chateau"]}

# sol autour du château, en grille (u, w) au pas de 1 m : pour poser portes, perron, pavage, haies
G = {"u0": -20.0, "w0": -35.0, "pas": 1.0, "nu": 76, "nw": 91}
uu, ww = np.meshgrid(G["u0"] + np.arange(G["nu"]), G["w0"] + np.arange(G["nw"]))  # [iw, iu]
gx = OX + uu * U[0] + ww * W[0]
gy = OY + uu * U[1] + ww * W[1]
fc = (gx - (OX - H)) / RES - 0.5
fr = ((OY + H) - gy) / RES - 0.5
z = ndimage.map_coordinates(ndimage.median_filter(mnt, 3), [fr, fc], order=1) - Z0
G["z"] = [round(float(v), 2) for v in z.ravel()]
scene["sol_grille"] = G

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
