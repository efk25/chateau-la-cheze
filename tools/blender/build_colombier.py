"""Intérieur du colombier : Blender headless → glTF + données pour la visite.

Usage : blender -b --factory-startup --python tools/blender/build_colombier.py
Entrée : tools/colombier.json (à corriger à la main)
Sorties : public/assets/models/colombier.glb, public/assets/data/interieurs.json (entrée « colombier »)
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from geo import *

R = json.loads((ROOT / "tools/colombier.json").read_text())
GROUPE[0] = "colombier"
for k, v in R["couleurs"].items():
    if not k.startswith("_"):
        mat(k, v)
mat("jour", R["couleurs"]["jour"], 0.9, emit=1.4)
mat("ampoule", R["couleurs"]["ampoule"], 0.5, emit=3.0)

u0, u1, w0, w1 = R["piece"]
cu, cw = (u0 + u1) / 2, (w0 + w1) / 2
EP = R["epaisseur_murs"]
# terre battue : juste au-dessus du point le plus haut du terrain dans la pièce (le relief ne doit pas la percer)
ZF = round(max(ground(u0 + (u1 - u0) * i / 8, w0 + (w1 - w0) * j / 8) for i in range(9) for j in range(9)) + 0.08, 2)
ZE = SOL + R["hauteur_murs"]
ZT = SOL + R["sommet"]
obstacles, lumieres = [], []


def mur(side):
    fuw = {"nord": lambda s, d: (s, w0 + d), "sud": lambda s, d: (s, w1 - d),
           "est": lambda s, d: (u1 - d, s), "ouest": lambda s, d: (u0 + d, s)}[side]

    class F:
        uw = staticmethod(fuw)

        @staticmethod
        def xyz(s, d, z):
            return P(*fuw(s, d), z)
    return F


LONG = {"nord": (u0, u1), "sud": (u0, u1), "est": (w0, w1), "ouest": (w0, w1)}

# ---------------------------------------------------------------- sol, murs chaulés, porte
box_uw("terre", u0 - 0.1, u1 + 0.1, w0 - 0.1, w1 + 0.1, ZF - 0.3, ZF, group="sol_colombier")
po = R["porte"]
for side in LONG:
    F = mur(side)
    a, b = LONG[side]
    if side == po["mur"]:
        c, lw = po["position"], po["largeur"]
        fbox("chaux", F, a, c - lw / 2, -EP + 0.06, 0, ZF, ZE)
        fbox("chaux", F, c + lw / 2, b, -EP + 0.06, 0, ZF, ZE)
        fbox("chaux", F, c - lw / 2, c + lw / 2, -EP + 0.06, 0, ZF + po["hauteur"], ZE)
        fbox("bois_sombre", F, c - lw / 2, c + lw / 2, -EP, -0.35, ZF, ZF + po["hauteur"])  # vantail
        for k in range(5):
            s = c - lw / 2 + lw * (k + 0.5) / 5
            fbox("bois", F, s - 0.08, s + 0.08, -0.36, -0.33, ZF + 0.02, ZF + po["hauteur"] - 0.02)
        fbox("bois", F, c - lw / 2 - 0.1, c + lw / 2 + 0.1, 0, 0.06, ZF + po["hauteur"], ZF + po["hauteur"] + 0.18)  # linteau
    else:
        fbox("chaux", F, a, b, -EP + 0.06, 0, ZF, ZE)

# boulins : grille régulière de niches sombres, chacune avec son seuil clair ; larmiers tous les n rangs
bo = R["boulins"]
for side in LONG:
    F = mur(side)
    a, b = LONG[side]
    n = int((b - a - 0.3) / bo["pas_h"])
    marge = (b - a - n * bo["pas_h"]) / 2
    rang, z = 0, ZF + bo["premier_rang"]
    while z + bo["hauteur"] < ZE - 0.25:
        for i in range(n + 1):
            s = a + marge + i * bo["pas_h"]
            if side == po["mur"] and abs(s - po["position"]) < po["largeur"] / 2 + 0.25 and z < ZF + po["hauteur"] + 0.4:
                continue
            fbox("boulin", F, s - bo["largeur"] / 2, s + bo["largeur"] / 2, 0, 0.01, z, z + bo["hauteur"])
            fbox("seuil", F, s - bo["largeur"] / 2 - 0.02, s + bo["largeur"] / 2 + 0.02, 0, 0.05, z - 0.03, z)
        if rang % bo["larmier_tous_les"] == bo["larmier_tous_les"] - 1:
            fbox("seuil", F, a, b, 0, 0.06, z + bo["hauteur"] + 0.04, z + bo["hauteur"] + 0.09)
        rang, z = rang + 1, z + bo["pas_v"]

# ---------------------------------------------------------------- dessous du toit en pyramide (tuiles, lattes, chevrons)
base = [(u0, w0), (u1, w0), (u1, w1), (u0, w1)]
apex = (cu, cw)
bm = B("tuile_dessous")
inner = [bm.verts.new(P(u, w, ZE)) for u, w in base] + [bm.verts.new(P(*apex, ZT))]
outer = [bm.verts.new(P(u, w, ZE + 0.1)) for u, w in base] + [bm.verts.new(P(*apex, ZT + 0.1))]
for i in range(4):
    j = (i + 1) % 4
    face(bm, (inner[i], inner[j], inner[4]))
    face(bm, (outer[j], outer[i], outer[4]))
    face(bm, (inner[j], inner[i], outer[i], outer[j]))


def sur_pan(i, t, f, off=0.08):
    """Point du pan i (entre les coins i et i+1) : t = 0 à l'égout, 1 au sommet ; f = position le long de l'égout."""
    (ua, wa), (ub, wb) = base[i], base[(i + 1) % 4]
    u, w = ua + (ub - ua) * f, wa + (wb - wa) * f
    return P(u + (apex[0] - u) * t, w + (apex[1] - w) * t, ZE + (ZT - ZE) * t - off)


for i in range(4):
    for k in range(1, 17):  # rangs de lattes : l'aspect « tuiles vues par-dessous » des photos
        t = k / 17
        seg3d("latte", sur_pan(i, t, 0), sur_pan(i, t, 1), 0.035)
    for k in range(1, 6):   # chevrons
        f = k / 6
        seg3d("bois", sur_pan(i, 0, f, 0.16), sur_pan(i, 0.97, 0.5 + (f - 0.5) * 0.03, 0.16), 0.06)
    seg3d("bois", P(*base[i], ZE - 0.05), P(*apex, ZT - 0.1), 0.1)  # arêtier
    seg3d("bois", P(*base[i], ZE - 0.08), P(*base[(i + 1) % 4], ZE - 0.08), 0.11)  # sablière

# entraits croisés, poinçon (arbre de l'échelle tournante) et contrefiches
seg3d("bois", P(u0, cw, ZE + 0.05), P(u1, cw, ZE + 0.05), 0.12)
seg3d("bois", P(cu, w0, ZE + 0.25), P(cu, w1, ZE + 0.25), 0.12)
seg3d("bois_sombre", P(cu, cw, ZF), P(cu, cw, ZT - 0.15), 0.13)
for i in range(4):
    (ua, wa) = base[i]
    seg3d("bois", P(cu, cw, ZE + 1.0), P(cu + (ua - cu) * 0.55, cw + (wa - cw) * 0.55, ZE + (ZT - ZE) * 0.45), 0.07)
obstacles.append(rect(cu - 0.25, cu + 0.25, cw - 0.25, cw + 0.25))

# échelle tournante : bras haut et bas fixés à l'arbre, échelle au bout, contrefiche
ec = R["echelle"]
a = math.radians(ec["angle"])
du, dw = math.cos(a), math.sin(a)
L = min(abs((u0 + 0.45 - cu) / du) if abs(du) > 1e-3 else 99, abs((w0 + 0.45 - cw) / dw) if dw < -1e-3 else abs((w1 - 0.45 - cw) / dw) if dw > 1e-3 else 99)
end = (cu + du * L, cw + dw * L)
pu, pw = -dw * ec["largeur"] / 2, du * ec["largeur"] / 2
for zb in (ZF + ec["bras_bas"], ZF + ec["bras_haut"]):
    seg3d("bois", P(cu, cw, zb), P(*end, zb), 0.07)
    seg3d("bois", P(end[0] - pu, end[1] - pw, zb), P(end[0] + pu, end[1] + pw, zb), 0.06)
seg3d("bois", P(cu + du * 0.3, cw + dw * 0.3, ZF + 1.3), P(cu + du * (L - 0.2), cw + dw * (L - 0.2), ZF + ec["bras_haut"] - 0.1), 0.06)
for sg in (-1, 1):
    seg3d("bois", P(end[0] + sg * pu, end[1] + sg * pw, ZF + 0.25), P(end[0] + sg * pu, end[1] + sg * pw, ZF + ec["bras_haut"] + 0.3), 0.035)
z = ZF + 0.5
while z < ZF + ec["bras_haut"] + 0.2:
    seg3d("bois", P(end[0] - pu, end[1] - pw, z), P(end[0] + pu, end[1] + pw, z), 0.018)
    z += 0.3
for t in (0.2, 0.5, 0.8, 1.0):  # le bras bas, à hauteur de genou, est un obstacle
    obstacles.append(rect(cu + du * L * t - 0.15, cu + du * L * t + 0.15, cw + dw * L * t - 0.15, cw + dw * L * t + 0.15))

# jours : lumière des lucarnes à trou d'envol, ampoule accrochée à l'arbre (PHOTO)
for side, s, h, r in R["jours"]:
    F = mur(side)
    slope_x = (ZT - ZE) / ((w1 - w0) / 2 if side in ("nord", "sud") else (u1 - u0) / 2)
    d = h / slope_x - 0.03
    extrude("jour", F, ellipse(s, ZE + h, r, r, n=16), d - 0.02, d)
    lumieres.append((F.xyz(s, d + 0.5, ZE + h), 3, 7))
lathe("ampoule", cu + 0.17, cw, ZE - 0.9, [(0.0001, 0), (0.06, 0.03), (0.06, 0.1), (0, 0.14)], n=8)
lumieres.append((P(cu + 0.4, cw, ZE - 0.8), 9, 10))

for r in ((u0 - 1, u1 + 1, w0 - 1, w0), (u0 - 1, u1 + 1, w1, w1 + 1), (u0 - 1, u0, w0, w1), (u1, u1 + 1, w0, w1)):
    obstacles.append(rect(*r))

export("colombier")

ecrire_interieur({
    "id": "colombier",
    "nom": "Le colombier",
    "sol": round(ZF, 3),
    "plafond": round(ZT, 3),
    "ambiance": {"ciel": "#f3f1ea", "sol": "#a39278", "intensite": 1.15, "soleil": 0.3},
    "obstacles": [[t3(u, w) for u, w in o] for o in obstacles],
    "lumieres": lumieres_json(lumieres),
    "arrivee": vue(u1 - 0.7, w1 - 0.7, u0 + 1.0, w0 + 1.5),
    "sorties": [
        {"vers": "la cour", "int": [hot(u1 - 0.6, po["position"], 1.0)], "ext": [hot(1.0, po["position"], 1.4)],
         "dehors": vue(1.4, po["position"], 14.0, 20.0), "dedans": vue(u1 - 0.8, po["position"], u0 + 1, w1 - 1)},
    ],
})
