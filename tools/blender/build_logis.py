"""Rez-de-chaussée du logis (intérieur visitable, pièces en enfilade) : Blender headless → glTF + données pour la visite.

Usage : blender -b --factory-startup --python tools/blender/build_logis.py
Entrée : tools/rez_de_chaussee.json (à corriger à la main), tools/chateau.json (repère)
Sorties : public/assets/models/rez_de_chaussee.glb
          public/assets/data/interieurs.json  (sol, obstacles, pièces, lumières, entrées/sorties)
"""
import sys, pathlib, random
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from geo import *

# fichier d'entrée : rez-de-chaussée par défaut, ou un étage (blender ... --python build_logis.py -- tools/premier_etage.json)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ENTREE = ROOT / (ARGS[0] if ARGS else "tools/rez_de_chaussee.json")
R = json.loads(ENTREE.read_text())
RDC = ENTREE.name == "rez_de_chaussee.json"
ID = R.get("id", "logis")
GROUPE[0] = ID
C = dict(json.loads((ROOT / "tools/rez_de_chaussee.json").read_text())["couleurs"], **R.get("couleurs", {}))
for k, v in C.items():
    if not k.startswith("_"):
        mat(k, v)
for k, r in (("parquet", 0.45), ("parquet_clair", 0.45), ("marbre_blanc", 0.25), ("marbre_rouge", 0.25),
             ("marbre_breche", 0.3), ("marbre", 0.3), ("table_jeu", 0.35), ("miroir", 0.15)):
    mat(k, C[k], r)
for k in ("laiton", "dore", "cuivre", "argent", "bronze"):
    mat(k, C[k], 0.35, 0.6)
mat("fer", C["fer"], 0.6, 0.3)
mat("abat_jour", C["abat_jour"], 0.6, emit=0.8)
mat("abat_jour_clair", C["abat_jour_clair"], 0.7, emit=0.5)
mat("ampoule", C["ampoule"], 0.5, emit=3.0)
mat("cristal", C["cristal"], 0.2, emit=0.6)
mat("jour", C["jour"], 0.9, emit=1.2)
for k in ("vitrail_bleu", "vitrail_rouge", "vitrail_clair"):
    mat(k, C[k], 0.4, emit=1.4)
mat("vaisselier", "#b6cec1")
for k, r in (("marbre_noir", 0.18), ("boulle", 0.3), ("ecran", 0.2), ("nappe_jaune", 0.9), ("velours_beige", 0.95)):
    if k in C:
        mat(k, C[k], r)
if "ambre" in C:
    mat("ambre", C["ambre"], 0.2, emit=0.9)
if "store" in C:
    mat("store", C["store"], 0.9, emit=0.9)
if "bronze_noir" in C:
    mat("bronze_noir", C["bronze_noir"], 0.4, 0.5)

ZF0 = SOL + R["sol"]  # plancher commun (z Blender)
ZF = ZF0              # plancher de la pièce en cours de construction (cf. « niveau »)
EXT = 0.4             # épaisseur des murs sans pièce voisine (SUPPOSÉ)
obstacles = []        # emprises (u, w) pour les collisions
niveaux = []          # zones de sol surélevé (marches, paliers, pièce plus haute) : (contour (u, w), hauteur Blender)
lumieres = []         # (xyz, intensité, portée, pièce)
rng = random.Random(7)


class Piece:
    def __init__(s, d):
        s.d, s.id = d, d["id"]
        s.u0, s.u1, s.w0, s.w1 = d["rect"]
        s.H = d["hauteur"]
        s.niv = d.get("niveau", 0.0)   # plancher plus haut que le plancher commun (m)
        s.ZC = ZF0 + s.niv + s.H
        s.ouv = {k: [] for k in ("nord", "sud", "est", "ouest")}

    def long(s, side):
        return (s.u0, s.u1) if side in ("nord", "sud") else (s.w0, s.w1)


PIECES = {d["id"]: Piece(d) for d in R["pieces"]}
OPP = {"nord": "sud", "sud": "nord", "est": "ouest", "ouest": "est"}
ANG = {"nord": 90, "sud": 270, "ouest": 0, "est": 180}


def frame(p, side):
    """Repère d'un mur vu de l'intérieur : s le long du mur, d vers l'intérieur de la pièce."""
    fuw = {"nord": lambda s, d: (s, p.w0 + d), "sud": lambda s, d: (s, p.w1 - d),
           "est": lambda s, d: (p.u1 - d, s), "ouest": lambda s, d: (p.u0 + d, s)}[side]

    class F:
        uw = staticmethod(fuw)

        @staticmethod
        def xyz(s, d, z):
            return P(*fuw(s, d), z)
    return F


def voisin(p, side, s=None):
    """Pièce de l'autre côté du mur (et épaisseur du mur), ou None."""
    best = None
    for q in PIECES.values():
        if q is p:
            continue
        gap = {"nord": p.w0 - q.w1, "sud": q.w0 - p.w1, "ouest": p.u0 - q.u1, "est": q.u0 - p.u1}[side]
        a, b = q.long(side)
        pa, pb = p.long(side)
        ok = (a - 1e-6 <= s <= b + 1e-6) if s is not None else (min(b, pb) - max(a, pa) > 0.3)
        ov = min(b, pb) - max(a, pa)
        if -1e-6 <= gap <= 1.2 and ok and (best is None or ov > best[2]):
            best = (q, gap, ov)
    return best and best[:2]


def epaisseur(p, side):
    v = voisin(p, side)
    return v[1] if v else EXT


# ---------------------------------------------------------------- ouvertures (une porte entre deux pièces est reportée chez la voisine)
for o in R["ouvertures"]:
    p = PIECES[o["piece"]]
    o = dict(o, ep=None)
    p.ouv[o["mur"]].append(o)
    if o["type"] in ("porte", "passage"):
        v = voisin(p, o["mur"], o["position"])
        if not v:
            raise SystemExit(f"pas de pièce voisine pour {o}")
        q, gap = v
        o["ep"] = gap
        q.ouv[OPP[o["mur"]]].append(dict(o, piece=q.id, mur=OPP[o["mur"]], miroir=True, bas=o.get("bas", 0.0) + p.niv - q.niv))

PORTE_MAT = {"iris": "porte_creme", "damas": "blanc_boiserie", "tenture": "boiserie_grise", "vert": "vert", "boiserie": "moulure",
             "enduit": "mur_cuisine", "pierre": "chene", "chaux": "chene"}
FOND = {"iris": "ocre", "damas": "blanc_boiserie", "tenture": "tenture", "vert": "vert", "boiserie": "boiserie",
        "enduit": "mur_cuisine", "pierre": "pierre", "chaux": "chaux"}
MOUL = {"iris": "moulure_blanche", "damas": "gris_bleu", "tenture": "gris_bleu", "vert": "moulure_blanche", "boiserie": "moulure",
        "enduit": "mur_cuisine", "pierre": "pierre", "chaux": "chaux"}


def ZF_():
    return ZF


def cadre(F, s0, s1, z0, z1, m, t=0.06, d=0.025, d0=0.0):
    fbox(m, F, s0, s1, d0, d0 + d, z0, z0 + t)
    fbox(m, F, s0, s1, d0, d0 + d, z1 - t, z1)
    fbox(m, F, s0, s0 + t, d0, d0 + d, z0, z1)
    fbox(m, F, s1 - t, s1, d0, d0 + d, z0, z1)


def vantail(F, s0, s1, z0, z1, m, d0, d1):
    """Vantail de porte à deux panneaux moulurés (à plat contre le mur)."""
    fbox(m, F, s0, s1, d0, d1, z0, z1)
    h = z1 - z0
    cadre(F, s0 + 0.08, s1 - 0.08, z0 + 0.18, z0 + h * 0.36, m, 0.035, 0.025, d1)
    cadre(F, s0 + 0.08, s1 - 0.08, z0 + h * 0.42, z1 - 0.15, m, 0.035, 0.025, d1)


def vantaux_ouverts(F, lo, hi, z1, m, ep, z0=None):
    """Deux vantaux ouverts à angle droit vers l'intérieur de la pièce, dans l'embrasure."""
    ZF = ZF_() if z0 is None else z0
    w = (hi - lo) / 2
    for s0, sg in ((lo, 1), (hi, -1)):
        a, b = sorted((s0, s0 + sg * 0.045))
        fbox(m, F, a, b, 0.0, w - 0.02, ZF, z1)
        for z0_, z1_ in ((ZF + 0.18, ZF + (z1 - ZF) * 0.36), (ZF + (z1 - ZF) * 0.42, z1 - 0.15)):
            a2, b2 = sorted((s0 + sg * 0.045, s0 + sg * 0.065))
            extrude(m, F, [(a2, z0_), (b2, z0_), (b2, z1_), (a2, z1_)], 0.08, w - 0.1)
        fbox("laiton", F, *sorted((s0 + sg * 0.045, s0 + sg * 0.08)), w - 0.12, w - 0.07, ZF + 1.0, ZF + 1.12)


# ---------------------------------------------------------------- murs : maçonnerie, embrasures, menuiseries
def murs(p):
    style = p.d["murs"]
    fond, moul, pm = FOND[style], MOUL[style], PORTE_MAT[style]
    for side in ("nord", "sud", "est", "ouest"):
        F = frame(p, side)
        a, b = p.long(side)
        v = voisin(p, side)
        dl = (v[1] / 2 - 0.005) if v else EXT - 0.06   # profondeur du parement dans le mur
        lst = sorted(p.ouv[side], key=lambda o: o["position"])
        s = a
        for o in lst:
            c, w, h = o["position"], o["largeur"], o["hauteur"]
            bas = o.get("bas", 0.0)
            lo, hi = c - w / 2, c + w / 2
            if lo > s:
                fbox(fond, F, s, lo, -dl, 0, ZF, p.ZC)
            t = o["type"]
            ep = (o["ep"] if o.get("ep") is not None else 2 * dl)
            dw = (ep - dl) if o.get("miroir") else dl            # profondeur de l'embrasure de ce côté
            emb = "pierre_brute" if o.get("pierre") else (fond if style in ("pierre", "chaux", "enduit") else moul)
            if t == "oeil":
                fbox(fond, F, lo, hi, -dl, 0, ZF, p.ZC)
                cz = ZF + bas + h / 2
                extrude("jour", F, ellipse(c, cz, w / 2, h / 2), 0.0, 0.012)
                ring("pierre", F, c, cz, w / 2, h / 2, 0.09, 0.0, 0.05)
            elif t == "fenetre":
                if bas > 0:
                    fbox(fond, F, lo, hi, -dl, 0, ZF, ZF + bas)
                    fbox(emb, F, lo - 0.04, hi + 0.04, -dl, 0.05, ZF + bas - 0.05, ZF + bas)
                fbox(fond, F, lo, hi, -dl, 0, ZF + bas + h, p.ZC)
                for s0, s1 in ((lo - 0.02, lo), (hi, hi + 0.02)):
                    fbox(emb, F, s0, s1, -dl, 0, ZF + bas, ZF + bas + h)
                fbox(emb, F, lo, hi, -dl, 0, ZF + bas + h, ZF + bas + h + 0.02)
                z0, z1 = ZF + bas, ZF + bas + h
                fbox("jour", F, lo, hi, -dl, -dl + 0.03, z0, z1)
                dm = -dl + 0.03
                for s0, s1 in ((lo, lo + 0.07), (hi - 0.07, hi), (c - 0.035, c + 0.035)):
                    fbox("menuiserie", F, s0, s1, dm, dm + 0.04, z0, z1)
                fbox("menuiserie", F, lo, hi, dm, dm + 0.04, z0, z0 + (0.5 if bas == 0 else 0.07))
                nk = max(2, round(h / 0.55))
                for k in range(1, nk):
                    z = z0 + (0.5 if bas == 0 else 0.07) + (h - (0.5 if bas == 0 else 0.07)) * k / nk
                    fbox("menuiserie", F, lo, hi, dm, dm + 0.03, z - 0.02, z + 0.02)
                if o.get("volets"):  # volets intérieurs fermés, filet de lumière au milieu
                    for s0, s1 in ((lo + 0.01, c - 0.01), (c + 0.01, hi - 0.01)):
                        fbox("volet", F, s0, s1, -0.14, -0.1, z0 + 0.01, z1 - 0.01)
                        for za, zb in ((z0 + 0.15, z0 + h * 0.3), (z0 + h * 0.34, z0 + h * 0.66), (z0 + h * 0.7, z1 - 0.15)):
                            cadre(F, s0 + 0.07, s1 - 0.07, za, zb, "volet", 0.03, 0.02, -0.1)
                    fbox("jour", F, c - 0.012, c + 0.012, -0.12, -0.105, z0 + 0.05, z1 - 0.05)
                    fbox("fer", F, c - 0.1, c - 0.07, -0.1, -0.07, z0 + 0.1, z1 - 0.1)
                    for z in (z0 + 0.4, z0 + h / 2, z1 - 0.4):
                        fbox("fer", F, c - 0.2, c - 0.05, -0.1, -0.075, z - 0.02, z + 0.02)
                if o.get("store"):  # store de voilage blanc déroulé devant la fenêtre (PHOTO palier) : on devine les carreaux
                    zs = z1 + 0.15
                    fbox("store", F, lo - 0.08, hi + 0.08, -dl + 0.1, -dl + 0.11, z0 + 0.15, zs)
                    for s_ in (lo + 0.05, c, hi - 0.05):
                        fbox("store_ombre", F, s_ - 0.03, s_ + 0.03, -dl + 0.11, -dl + 0.113, z0 + 0.15, z1)
                    for k in range(1, nk + 1):
                        zz = z0 + (0.5 if bas == 0 else 0.07) + (h - (0.5 if bas == 0 else 0.07)) * k / nk
                        fbox("store_ombre", F, lo, hi, -dl + 0.11, -dl + 0.113, zz - 0.025, zz + 0.025)
                    seg3d("fer", F.xyz(lo - 0.12, -dl + 0.1, zs + 0.04), F.xyz(hi + 0.12, -dl + 0.1, zs + 0.04), 0.03)
                if o.get("niche"):  # fenêtre au fond d'une niche : embrasure profonde, arc en pénétration dans la voûte
                    e = o["niche"]
                    for sa, sb in ((lo - 0.35, lo - 0.02), (hi + 0.02, hi + 0.35)):
                        fbox("pierre", F, sa, sb, 0, e, ZF, z1 + 0.1)
                    rx = w / 2 + 0.35
                    ring("pierre", F, c, z1 + 0.1, rx, 0.75, 0.12, 0, e, 0, math.pi, n=16)
                    extrude("ombre_pierre", F, ellipse(c, z1 + 0.1, rx, 0.75, 0, math.pi, n=16), 0.0, 0.004)   # lunette dans l'ombre
                    fbox("pierre", F, lo - 0.35, hi + 0.35, 0, e, ZF + bas - 0.05, ZF + bas)   # appui
                if o.get("voilage"):  # cantonnière de voilage blanc en haut de la fenêtre
                    fbox("voilage", F, lo - 0.12, hi + 0.12, 0.02, 0.07, z1 - 0.32, z1 + 0.12)
                    for k in range(7):
                        x = lo - 0.05 + (w + 0.1) * (k + 0.5) / 7
                        extrude("voilage", F, ellipse(x, z1 - 0.32, (w + 0.1) / 14, 0.08, math.pi, 2 * math.pi, n=8) + [(x - (w + 0.1) / 14, z1 - 0.32)], 0.02, 0.07)
                if o.get("rideaux"):  # rideaux à fleurs, plis et embrasses (billard)
                    tissu = o.get("tissu", "rideau")
                    for sgn in (-1, 1):
                        s0 = c + sgn * (w / 2 + 0.05)
                        for k in range(6):
                            sa, sb = sorted((s0 - sgn * 0.08 * k + sgn * 0.33, s0 - sgn * 0.08 * (k + 1) + sgn * 0.33))
                            dk = 0.06 + 0.06 * (k % 2)
                            fbox(tissu, F, sa, sb + 0.01, 0.04, 0.04 + dk, ZF + 0.02, p.ZC - 0.25)
                        fbox(tissu, F, s0 - 0.1 + sgn * 0.1, s0 + 0.12 + sgn * 0.1, 0.03, 0.2, ZF + 1.0, ZF + 1.08)
                    seg3d("laiton", F.xyz(lo - 0.55, 0.12, p.ZC - 0.22), F.xyz(hi + 0.55, 0.12, p.ZC - 0.22), 0.02)
            else:  # portes, passages, sorties
                imp = o.get("imposte", 0.0)
                Z0 = ZF + bas   # seuil (porte sur un palier)
                if bas > 0:
                    fbox(fond, F, lo, hi, -dl, 0, ZF, Z0)
                fbox(fond, F, lo, hi, -dl, 0, Z0 + h, p.ZC)
                for s0, s1 in ((lo - 0.02, lo), (hi, hi + 0.02)):
                    fbox(emb, F, s0, s1, -dw, 0, Z0, Z0 + h)
                fbox(emb, F, lo, hi, -dw, 0, Z0 + h, Z0 + h + 0.02)
                if t in ("porte", "passage") and not o.get("miroir"):  # seuil sur toute l'épaisseur du mur
                    fbox("chene" if style != "pierre" else "pierre", F, lo, hi, -ep, 0, Z0 - 0.15, Z0)
                if style not in ("pierre", "chaux"):  # chambranle
                    fbox(moul, F, lo - 0.12, lo, 0, 0.05, Z0, Z0 + h + 0.12)
                    fbox(moul, F, hi, hi + 0.12, 0, 0.05, Z0, Z0 + h + 0.12)
                    fbox(moul, F, lo - 0.12, hi + 0.12, 0, 0.05, Z0 + h, Z0 + h + 0.12)
                pm = o.get("teinte", pm)
                if o.get("cintre"):  # porte cintrée (arc surbaissé) : écoinçons de pierre au-dessus du vantail
                    rz, top = o["cintre"], Z0 + h
                    for sg in (-1, 1):
                        side = c + sg * w / 2
                        arc = [(c + sg * (w / 2) * math.cos(a), top - rz + rz * math.sin(a)) for a in [math.pi / 2 * i / 8 for i in range(9)]]
                        poly = [(side, top)] + arc
                        extrude(fond, F, poly if sg < 0 else poly[::-1], -dw, 0.012)
                    ring("pierre", F, c, top - rz, w / 2 + 0.02, rz + 0.02, 0.1, 0.0, 0.04, 0, math.pi, n=12)
                if t == "porte_fermee":
                    for s0, s1 in ((lo, c - 0.004), (c + 0.004, hi)) if w > 1.0 else ((lo, hi),):
                        vantail(F, s0, s1, Z0, Z0 + h, pm, -0.06, 0.0)
                    fbox("laiton", F, c + (0.05 if w > 1 else w / 2 - 0.12), c + (0.08 if w > 1 else w / 2 - 0.09), 0, 0.06, Z0 + 1.0, Z0 + 1.15)
                elif t == "porte" and not o.get("miroir"):
                    vantaux_ouverts(F, lo, hi, Z0 + h - o.get("cintre", 0), pm, ep, Z0)
                elif t == "sortie":
                    fbox("jour", F, lo, hi, -dl, -dl + 0.03, Z0, Z0 + h - imp)
                    if imp:  # imposte vitrée (vitrail bleu et rouge)
                        z0, z1 = Z0 + h - imp, Z0 + h
                        fbox("chene", F, lo, hi, -dl + 0.03, -dl + 0.09, z0 - 0.06, z0 + 0.02)
                        fbox("chene", F, c - 0.04, c + 0.04, -dl + 0.03, -dl + 0.09, z0, z1)
                        for sa, sb in ((lo + 0.06, c - 0.06), (c + 0.06, hi - 0.06)):
                            fbox("vitrail_rouge", F, sa, sb, -dl + 0.03, -dl + 0.05, z0 + 0.05, z1 - 0.05)
                            fbox("vitrail_clair", F, sa + 0.04, sb - 0.04, -dl + 0.05, -dl + 0.06, z0 + 0.09, z1 - 0.09)
                            n = 3
                            for i in range(n):
                                for j in range(4):
                                    x = sa + 0.04 + (sb - sa - 0.08) * (i + 0.5) / n
                                    z = z0 + 0.09 + (z1 - z0 - 0.18) * (j + 0.5) / 4
                                    extrude("vitrail_bleu", F, [(x - 0.05, z), (x, z - 0.06), (x + 0.05, z), (x, z + 0.06)], -dl + 0.06, -dl + 0.065)
                    vantaux_ouverts(F, lo, hi, Z0 + h - imp, pm if t != "sortie" or style != "pierre" else "chene", ep, Z0)
            s = hi
        if b > s:
            fbox(fond, F, s, b, -dl, 0, ZF, p.ZC)
        habillage(p, side, F, a, b, lst)


def segments(a, b, lst, marge=0.14):
    """Pans de mur entre les ouvertures."""
    out, s = [], a
    for o in lst:
        e = o["position"] - o["largeur"] / 2 - marge
        if e - s > 0.3:
            out.append((s, e))
        s = o["position"] + o["largeur"] / 2 + marge
    if b - s > 0.3:
        out.append((s, b))
    return out


def panneaux(F, a, b, z0, z1, m, larg=1.25, d0=0.0):
    if b - a < 0.35:
        return
    n = max(1, round((b - a) / larg))
    for i in range(n):
        s0, s1 = a + (b - a) * i / n + 0.09, a + (b - a) * (i + 1) / n - 0.09
        cadre(F, s0, s1, z0, z1, m, d0=d0)


def feuille(F, x, z0, h, pen, w=0.028, m="iris_feuille"):
    """Feuille d'iris peinte (lancette) sur un mur."""
    extrude(m, F, [(x - w / 2, z0), (x + w / 2, z0), (x + pen + 0.004, z0 + h), (x + pen - 0.004, z0 + h)], 0.003, 0.006)


def iris(F, x, z):
    """Fleur d'iris peinte : pétales jaunes et un cœur brun."""
    for a in (-1.2, -0.5, 0.5, 1.2):
        extrude("iris_fleur", F, ellipse(x + 0.045 * math.sin(a), z + 0.035 * math.cos(a), 0.026, 0.05, n=8), 0.006, 0.008)
    extrude("iris_coeur", F, ellipse(x, z - 0.01, 0.012, 0.012, n=6), 0.008, 0.009)


def habillage(p, side, F, a, b, lst):
    """Décor des murs selon le style de la pièce (boiseries, damas, toiles peintes, pierre…)."""
    st, H = p.d["murs"], p.H
    moul = MOUL[st]
    segs = segments(a, b, lst)
    if st not in ("chaux", "pierre"):
        fbox("moulure_blanche" if st in ("vert", "damas") else ("chene" if st == "enduit" else moul), F, a, b, 0, 0.03, ZF, ZF + 0.14)
    if st == "boiserie":
        for s0, s1 in segs:
            fbox(moul, F, s0, s1, 0, 0.04, ZF + 0.9, ZF + 0.96)
            panneaux(F, s0, s1, ZF + 0.2, ZF + 0.84, moul)
            panneaux(F, s0, s1, ZF + 1.05, ZF + H - 0.42, moul)
    elif st == "damas":
        for s0, s1 in segs:
            fbox(moul, F, s0, s1, 0, 0.04, ZF + 0.92, ZF + 0.98)
            panneaux(F, s0, s1, ZF + 0.22, ZF + 0.82, moul)
            n = max(1, round((s1 - s0) / 1.7))
            for i in range(n):
                pa, pb = s0 + (s1 - s0) * i / n + 0.12, s0 + (s1 - s0) * (i + 1) / n - 0.12
                za, zb = ZF + 1.12, ZF + H - 0.6
                fbox("damas", F, pa, pb, 0, 0.008, za, zb)
                cadre(F, pa - 0.06, pb + 0.06, za - 0.06, zb + 0.06, moul, 0.07, 0.03)
                cadre(F, pa - 0.14, pb + 0.14, za - 0.14, zb + 0.14, "moulure_blanche", 0.04, 0.02)
                for i2 in range(int((pb - pa) / 0.28)):
                    for j2 in range(int((zb - za) / 0.34)):
                        x = pa + 0.14 + i2 * 0.28 + (0.14 if j2 % 2 else 0)
                        z = za + 0.17 + j2 * 0.34
                        if x < pb - 0.08:
                            extrude("damas_motif", F, [(x - 0.06, z), (x, z - 0.1), (x + 0.06, z), (x, z + 0.1)], 0.008, 0.012)
                cadre(F, pa - 0.06, pb + 0.06, ZF + H - 0.48, ZF + H - 0.24, moul, 0.04, 0.025)
    elif st == "vert":
        for s0, s1 in segs:
            fbox(moul, F, s0, s1, 0, 0.04, ZF + 0.82, ZF + 0.88)
            panneaux(F, s0, s1, ZF + 0.2, ZF + 0.74, moul, 0.9)
            n = max(1, round((s1 - s0) / 1.15))
            for i in range(n):
                pa, pb = s0 + (s1 - s0) * i / n + 0.1, s0 + (s1 - s0) * (i + 1) / n - 0.1
                za, zb = ZF + 1.05, ZF + H - 0.75
                if pb - pa > 0.6:  # toile peinte en camaïeu (paysage) dans un cadre chantourné
                    fbox("toile", F, pa + 0.05, pb - 0.05, 0, 0.01, za + 0.05, zb - 0.05)
                    for k in range(5):
                        x = pa + 0.15 + (pb - pa - 0.3) * rng.random()
                        z = za + 0.25 + (zb - za) * 0.45 * rng.random()
                        extrude("toile_ombre", F, ellipse(x, z + 0.25, 0.09 + 0.08 * rng.random(), 0.22 + 0.15 * rng.random(), n=10), 0.01, 0.013)
                        fbox("toile_ombre", F, x - 0.01, x + 0.01, 0.01, 0.013, za + 0.12, z + 0.1)
                    fbox("toile_ombre", F, pa + 0.05, pb - 0.05, 0.01, 0.012, za + 0.05, za + 0.2)
                cadre(F, pa, pb, za, zb, moul, 0.06, 0.03)
                ring(moul, F, (pa + pb) / 2, zb, (pb - pa) / 2 * 0.55, 0.14, 0.05, 0.0, 0.03, 0, math.pi, n=10)
                cadre(F, pa, pb, ZF + H - 0.62, ZF + H - 0.3, moul, 0.04, 0.025)
    elif st == "tenture":
        for s0, s1 in segs:
            fbox("boiserie_grise", F, s0, s1, 0, 0.015, ZF + 0.14, ZF + 0.95)
            fbox(moul, F, s0, s1, 0, 0.04, ZF + 0.92, ZF + 0.98)
            panneaux(F, s0, s1, ZF + 0.24, ZF + 0.82, moul, 1.0, 0.015)
            cadre(F, s0 + 0.15, s1 - 0.15, ZF + 1.2, ZF + H - 0.35, moul, 0.035, 0.02)
        for o in lst:  # boiseries grises autour des ouvertures (cf. photo)
            if o["type"] in ("fenetre", "sortie"):
                c, w, h = o["position"], o["largeur"], o["hauteur"]
                for sg in (-1, 1):
                    sa, sb = sorted((c + sg * (w / 2 + 0.12), c + sg * (w / 2 + 0.42)))
                    fbox("boiserie_grise", F, sa, sb, 0, 0.02, ZF + 0.14, ZF + h + 0.4)
                    cadre(F, sa + 0.05, sb - 0.05, ZF + 1.1, ZF + h + 0.3, moul, 0.03, 0.02, 0.02)
                fbox("boiserie_grise", F, c - w / 2 - 0.42, c + w / 2 + 0.42, 0, 0.02, ZF + h + 0.12, ZF + h + 0.42)
    elif st == "iris":  # enduit ocre peint : frise d'iris et de roseaux en haut, iris au pied des murs (PHOTO salon)
        for s0, s1 in segs:
            za, zb = ZF + H - 0.82, ZF + H - 0.3
            x = s0 + 0.08
            k = 0
            while x < s1 - 0.12:   # guirlande continue de roseaux couchés et d'iris (frise du haut)
                sg = 1 if k % 2 else -1
                for j in range(3):
                    feuille(F, x + 0.03 * j, za + 0.04 + 0.05 * j, 0.3 + 0.15 * rng.random(), sg * (0.12 + 0.1 * rng.random()), 0.03)
                if k % 3 == 0:
                    iris(F, x + sg * 0.1, za + 0.3 + 0.1 * rng.random())
                x += 0.12 + 0.05 * rng.random()
                k += 1
            fbox("ocre_fonce", F, s0, s1, 0, 0.012, ZF + 0.14, ZF + 0.32)   # soubassement peint
            x = s0 + 0.25
            while x < s1 - 0.25:  # grandes touffes d'iris jaunes au pied du mur
                for k in range(7):
                    feuille(F, x - 0.15 + 0.05 * k, ZF + 0.32, 0.45 + 0.75 * rng.random(), (k - 3) * 0.07 + (rng.random() - 0.5) * 0.08, 0.035)
                for k in range(rng.choice((2, 3))):
                    xi = x - 0.12 + 0.12 * k + (rng.random() - 0.5) * 0.05
                    zf = ZF + 1.05 + 0.5 * rng.random()
                    fbox("iris_tige", F, xi - 0.007, xi + 0.007, 0, 0.005, ZF + 0.32, zf)
                    iris(F, xi, zf + 0.03)
                    iris(F, xi + 0.04, zf - 0.18)
                x += 0.55 + 0.45 * rng.random()
    elif st == "pierre":  # pierre de taille : joints
        pans = segments(a, b, lst, 0.0)
        for z in [ZF + 0.3 + 0.44 * k for k in range(int(H / 0.44))]:
            for s0, s1 in (pans if z < ZF + max([o["hauteur"] for o in lst] + [0]) + 0.05 else [(a, b)]):
                fbox("joint_pierre", F, s0, s1, 0, 0.004, z - 0.006, z + 0.006)
        for k in range(int(H / 0.44)):
            z0 = ZF + 0.3 + 0.44 * (k - 1) if k else ZF
            off = 0.45 if k % 2 else 0.0
            s = a + off + 0.9
            while s < b - 0.05:
                if not any(o["position"] - o["largeur"] / 2 - 0.1 < s < o["position"] + o["largeur"] / 2 + 0.1 for o in lst):
                    fbox("joint_pierre", F, s - 0.006, s + 0.006, 0, 0.004, z0, ZF + 0.3 + 0.44 * k)
                s += 0.9
        cx = p.d.get("creux")
        if cx and side == "nord" and abs(cx[2] - p.w0) < 1e-6:  # pas de plinthe au-dessus de la trémie
            pans = [q for s0, s1 in pans for q in ((s0, min(s1, cx[0])), (max(s0, cx[1]), s1)) if q[1] - q[0] > 0.05]
        for s0, s1 in pans:
            fbox("pierre", F, s0, s1, 0, 0.05, ZF, ZF + 0.3)
    # corniche
    if p.d["plafond"]["type"] in ("plat", "rosace", "caissons") or p.d["plafond"].get("corniche"):
        m = "plafond" if st != "boiserie" else "plafond"
        fbox(m, F, a, b, 0, 0.22, ZF + H - 0.2, p.ZC)
        fbox(m, F, a, b, 0, 0.3, ZF + H - 0.06, p.ZC)
        fbox(moul if st != "damas" else "moulure_blanche", F, a, b, 0, 0.1, ZF + H - 0.3, ZF + H - 0.2)


# ---------------------------------------------------------------- plafonds
def plafond(p):
    pl = p.d["plafond"]
    t = pl["type"]
    u0, u1, w0, w1, ZC = p.u0, p.u1, p.w0, p.w1, p.ZC
    if t != "charpente":
        box_uw("plafond", u0 - 0.05, u1 + 0.05, w0 - 0.05, w1 + 0.05, ZC, ZC + 0.15)
    if t == "caissons":  # grille de poutres moulurées, angles coupés (octogones)
        nu, nw = pl["nu"], pl["nw"]
        us = [u0 + (u1 - u0) * i / nu for i in range(nu + 1)]
        ws = [w0 + (w1 - w0) * j / nw for j in range(nw + 1)]
        for u in us[1:-1]:
            box_uw("plafond", u - 0.09, u + 0.09, w0, w1, ZC - 0.16, ZC + 0.02)
        for w in ws[1:-1]:
            box_uw("plafond", u0, u1, w - 0.09, w + 0.09, ZC - 0.16, ZC + 0.02)
        for i in range(nu):
            for j in range(nw):
                for su, sw in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    cu, cw = us[i + su], ws[j + sw]
                    du, dw = (1 if su == 0 else -1), (1 if sw == 0 else -1)
                    seg3d("plafond", P(cu + du * 0.55, cw, ZC - 0.07), P(cu, cw + dw * 0.55, ZC - 0.07), 0.07)
    elif t == "rosace":  # rosace de stuc et rocailles
        cu, cw = (u0 + u1) / 2, (w0 + w1) / 2
        lathe("platre", cu, cw, ZC - 0.1, [(0.0001, 0), (0.25, 0.02), (0.6, 0.06), (0.75, 0.09), (0.75, 0.1)], n=24)
        for k in range(14):
            a = 2 * math.pi * k / 14
            r = 0.85 + 0.12 * (k % 2)
            lathe("platre", cu + r * math.cos(a), cw + r * math.sin(a), ZC - 0.06, [(0.0001, 0), (0.13, 0.03), (0.11, 0.06)], n=8)
        for su in (u0 + 0.6, u1 - 0.6):
            for sw in (w0 + 0.6, w1 - 0.6):
                lathe("platre", su, sw, ZC - 0.05, [(0.0001, 0), (0.25, 0.03), (0.2, 0.05)], n=10)
    elif t == "poutres":  # poutres maîtresses et solives (plafond à la française)
        pas = pl["pas"]
        if pl["sens"] == "u":
            for w in pl["maitresses"]:
                box_uw("plafond", u0, u1, w - 0.17, w + 0.17, ZC - 0.42, ZC)
            for u in pl.get("traverses", []):
                box_uw("plafond", u - 0.17, u + 0.17, w0, w1, ZC - 0.42, ZC)
            u = u0 + pas / 2
            while pas and u < u1 - 0.05:
                box_uw("plafond", u - 0.06, u + 0.06, w0, w1, ZC - 0.17, ZC)
                u += pas
        else:
            for u in pl["maitresses"]:
                box_uw("plafond", u - 0.17, u + 0.17, w0, w1, ZC - 0.42, ZC)
            for w in pl.get("traverses", []):
                box_uw("plafond", u0, u1, w - 0.17, w + 0.17, ZC - 0.42, ZC)
            w = w0 + pas / 2
            while pas and w < w1 - 0.05:
                box_uw("plafond", u0, u1, w - 0.06, w + 0.06, ZC - 0.17, ZC)
                w += pas
    elif t == "voute":  # voûte en berceau surbaissé, doubleaux sur pilastres, faux joints
        # sens = direction de l'axe du berceau : "w" (défaut, l'arc franchit u) ou "u" (l'arc franchit w)
        zn, fl = ZF + pl["naissance"], pl["fleche"]
        axe_u = pl.get("sens", "w") == "u"
        a0_, a1_, l0, l1 = (w0, w1, u0, u1) if axe_u else (u0, u1, w0, w1)

        def Q(a, l, z):  # (travers, long, z) -> point Blender
            return P(l, a, z) if axe_u else P(a, l, z)

        def boite(m, a0, a1, la, lb, z0, z1):
            if axe_u:
                box_uw(m, la, lb, a0, a1, z0, z1)
            else:
                box_uw(m, a0, a1, la, lb, z0, z1)
        ca, r2 = (a0_ + a1_) / 2, (a1_ - a0_) / 2
        R_ = (r2 * r2 + fl * fl) / (2 * fl)
        zc_ = zn + fl - R_

        def arc(rr, n=14, inset=0.0):
            a0 = math.asin(min(1.0, (r2 - inset) / R_))
            return [(ca + rr * math.sin(-a0 + 2 * a0 * k / n), zc_ + rr * math.cos(-a0 + 2 * a0 * k / n)) for k in range(n + 1)]

        def bande(m, rr0, rr1, la, lb, inset=0.0):
            lo_, hi_ = arc(rr0, inset=inset), arc(rr1, inset=inset)
            bm = B(m)
            for (ua, za), (ub, zb), (uc, zc2), (ud, zd) in zip(lo_, lo_[1:], hi_, hi_[1:]):
                q = [(ua, za), (ub, zb), (ud, zd), (uc, zc2)]
                loops = [[bm.verts.new(Q(x, la, z)) for x, z in q], [bm.verts.new(Q(x, lb, z)) for x, z in q]]
                if axe_u:
                    loops.reverse()
                solid(bm, loops)
        bande("pierre", R_, R_ + 0.1, l0, l1)
        for k in range(1, int((l1 - l0) / 0.48)):
            l = l0 + k * 0.48
            bande("joint_pierre", R_ - 0.004, R_, l - 0.006, l + 0.006)
        for ld in pl["doubleaux"]:
            bande("pierre", R_ - 0.14, R_ + 0.02, ld - 0.22, ld + 0.22, inset=0.12)
            for a, sg in ((a0_, 1), (a1_, -1)):
                aa, ab = sorted((a, a + sg * 0.12))
                boite("pierre", aa, ab, ld - 0.22, ld + 0.22, ZF, zn - 0.2)
                aa, ab = sorted((a, a + sg * 0.2))
                boite("pierre", aa, ab, ld - 0.28, ld + 0.28, zn - 0.2, zn)
                boite("joint_pierre", aa, ab, ld - 0.29, ld + 0.29, zn - 0.21, zn - 0.19)
        for a, sg in ((a0_, 1), (a1_, -1)):  # imposte (cordon à la naissance)
            aa, ab = sorted((a, a + sg * 0.08))
            boite("pierre", aa, ab, l0, l1, zn - 0.12, zn)
    elif t == "charpente":  # charpente de chêne apparente : toit à croupes, entraits, poinçons, chevrons, voliges
        H, zt = p.H, ZF + pl["faitage"]
        zw = ZF + H
        cu = (u0 + u1) / 2
        cr = pl["croupe"]
        r0, r1 = (cu, w0 + cr, zt), (cu, w1 - cr, zt)
        co = [(u0, w0, zw), (u1, w0, zw), (u1, w1, zw), (u0, w1, zw)]
        pans = [[co[0], co[3], r1, r0], [co[2], co[1], r0, r1], [co[1], co[0], r0], [co[3], co[2], r1]]
        bm = B("chene_clair")
        for pan in pans:
            lo = [bm.verts.new(P(*q)) for q in pan]
            hi = [bm.verts.new(P(q[0], q[1], q[2] + 0.05)) for q in pan]
            solid(bm, [lo, hi])
        # voliges : rives sombres parallèles à l'égout
        for k in range(1, 9):
            f = k / 9
            for pan in pans[:2]:
                a_, b_ = pan[0], pan[1]
                c_, d_ = pan[3], pan[2]
                A_ = [a_[i] + (c_[i] - a_[i]) * f for i in range(3)]
                B_ = [b_[i] + (d_[i] - b_[i]) * f for i in range(3)]
                seg3d("chene", P(A_[0], A_[1], A_[2] - 0.01), P(B_[0], B_[1], B_[2] - 0.01), 0.008)
        sab = 0.12
        for (ua, wa, _), (ub, wb, _) in zip(co, co[1:] + co[:1]):  # sablières
            seg3d("chene", P(ua, wa, zw - sab), P(ub, wb, zw - sab), sab)
        for q in co:  # arêtiers
            r = r0 if q[1] == w0 else r1
            seg3d("chene", P(q[0], q[1], zw - 0.05), P(r[0], r[1], zt - 0.1), 0.09)
        seg3d("chene", P(*r0[:2], zt - 0.12), P(*r1[:2], zt - 0.12), 0.1)  # faîtage
        w = w0 + 0.45
        while w < w1 - 0.3:  # chevrons
            for ue in (u0, u1):
                wr = min(max(w, r0[1]), r1[1])
                seg3d("chene", P(ue, w, zw - 0.05), P(cu - (cu - ue) * 0.02, wr, zt - 0.08 - 0.02), 0.045)
            w += 0.5
        for we in pl["entraits"]:  # fermes : entrait, poinçon, arbalétriers, jambes de force
            seg3d("chene", P(u0 - 0.1, we, zw - 0.15), P(u1 + 0.1, we, zw - 0.15), 0.14)
            seg3d("chene", P(cu, we, zw - 0.05), P(cu, we, zt - 0.1), 0.09)
            for ue in (u0, u1):
                seg3d("chene", P(ue, we, zw), P(cu, we, zt - 0.15), 0.1)
                seg3d("chene", P(cu, we, zw + 0.25), P((ue + cu) / 2, we, (zw + zt) / 2 - 0.05), 0.06)
            seg3d("chene", P(cu, we, zt - 0.35), P(cu, (we + r0[1] if we < (w0 + w1) / 2 else we + r1[1]) / 2, zt - 0.15), 0.05)
        for ue, sg in ((u0, 1), (u1, -1)):  # pannes
            up = ue + sg * (cu - ue) * 0.5
            seg3d("chene", P(up, w0 + cr * 0.5, (zw + zt) / 2 - 0.12), P(up, w1 - cr * 0.5, (zw + zt) / 2 - 0.12), 0.08)


# ---------------------------------------------------------------- sols
def moins(r, h):
    """Rectangle (u0, u1, w0, w1) privé du rectangle h (trémie d'un escalier) : liste de rectangles."""
    if not h:
        return [r]
    u0, u1, w0, w1 = r
    a, b, c, d = h
    out = [(u0, a, w0, w1), (b, u1, w0, w1), (a, b, w0, c), (a, b, d, w1)]
    return [q for q in out if q[1] - q[0] > 1e-3 and q[3] - q[2] > 1e-3]


def sol(p):
    t = p.d["sol"]
    u0, u1, w0, w1 = p.u0, p.u1, p.w0, p.w1
    base = {"parquet": "parquet", "versailles": "parquet_clair", "damier": "marbre_blanc", "cabochons": "tomette",
            "dalles": "dalle", "dalles_chapelle": "dalle_chapelle"}[t]
    base = p.d.get("teinte_sol", base)
    for r in moins((u0 - 0.03, u1 + 0.03, w0 - 0.03, w1 + 0.03), p.d.get("creux")):
        box_uw(base, *r, ZF - 0.15, ZF)
    z1, z2 = ZF + 0.001, ZF + 0.003
    if t == "parquet":
        w = w0 + 0.18
        while w < w1:
            box_uw("joint_parquet", u0, u1, w - 0.004, w + 0.004, ZF, z1)
            w += 0.18
    elif t == "versailles":  # panneaux carrés à entrelacs diagonaux
        n = 1.0
        u = u0
        while u <= u1 + 1e-6:
            box_uw("joint_parquet", u - 0.02, u + 0.02, w0, w1, ZF, z1)
            u += n
        w = w0
        while w <= w1 + 1e-6:
            box_uw("joint_parquet", u0, u1, w - 0.02, w + 0.02, ZF, z1)
            w += n
        u = u0
        while u < u1 - 0.1:
            w = w0
            while w < w1 - 0.1:
                ue, we = min(u + n, u1), min(w + n, w1)
                cu, cw = (u + ue) / 2, (w + we) / 2
                for (ua, wa), (ub, wb) in (((cu, w), (ue, cw)), ((ue, cw), (cu, we)), ((cu, we), (u, cw)), ((u, cw), (cu, w))):
                    du, dw = ub - ua, wb - wa
                    L = math.hypot(du, dw)
                    nu_, nw_ = -dw / L * 0.012, du / L * 0.012
                    prism_uw("joint_parquet", [(ua + nu_, wa + nw_), (ub + nu_, wb + nw_), (ub - nu_, wb - nw_), (ua - nu_, wa - nw_)], ZF, z1)
                w += n
            u += n
    elif t == "damier":
        k = 0.5
        i = 0
        u = u0
        while u < u1 - 1e-6:
            j = 0
            w = w0
            while w < w1 - 1e-6:
                if (i + j) % 2:
                    box_uw("marbre_rouge", u, min(u + k, u1), w, min(w + k, w1), ZF, z1)
                j += 1
                w += k
            i += 1
            u += k
    elif t == "cabochons":  # carreaux octogonaux blancs et cabochons bleu nuit (ou noirs)
        k = p.d.get("pas_cabochons", 0.32)
        cm = p.d.get("cabochon", "cabochon")
        cx = p.d.get("creux")

        def dedans(u, w, e=0.0):
            return cx and cx[0] - e < u < cx[1] + e and cx[2] - e < w < cx[3] + e

        def jt(a0, a1, b0, b1):
            for q in moins((a0, a1, b0, b1), cx and (max(cx[0], a0), min(cx[1], a1), max(cx[2], b0), min(cx[3], b1))) if cx and cx[0] < a1 and cx[1] > a0 and cx[2] < b1 and cx[3] > b0 else [(a0, a1, b0, b1)]:
                box_uw("joint_dalle", *q, ZF, z1)
        u = u0 + 0.12
        while u < u1:
            jt(u - 0.004, u + 0.004, w0, w1)
            u += k
        w = w0 + 0.1
        while w < w1:
            jt(u0, u1, w - 0.004, w + 0.004)
            w += k
        r = 0.075 * k / 0.32
        u = u0 + 0.12
        while u < u1:
            w = w0 + 0.1
            while w < w1:
                if not dedans(u, w, r):
                    prism_uw(cm, [(u - r, w), (u, w - r), (u + r, w), (u, w + r)], ZF, z2)
                w += k
            u += k
    else:  # dalles de pierre, rangs droits à joints décalés
        big = t == "dalles_chapelle"
        jm = "joint_dalle"
        w = w0
        cx = p.d.get("creux")

        def bj(*r):
            for q in moins(r, cx and (max(cx[0], r[0]), min(cx[1], r[1]), max(cx[2], r[2]), min(cx[3], r[3]))) if cx and cx[0] < r[1] and cx[1] > r[0] and cx[2] < r[3] and cx[3] > r[2] else [r]:
                box_uw(jm, *q, ZF, z1)
        while w < w1 - 0.05:
            hw = (0.75 if big else 0.6) + (0.25 if big else 0.1) * rng.random()
            bj(u0, u1, w - 0.005, w + 0.005)
            u = u0 + rng.random() * 0.5
            while u < u1 - 0.1:
                bj(u - 0.005, u + 0.005, w, min(w + hw, w1))
                u += (0.8 if big else 0.55) + (0.6 if big else 0.45) * rng.random()
            w += hw


# ---------------------------------------------------------------- mobilier
class Meuble:
    """Repère local d'un meuble : x le long, y vers l'avant (direction angle), z depuis le plancher."""

    def __init__(self, cu, cw, ang=0.0, z0=0.0):
        a = math.radians(ang)
        self.c, self.f, self.l = (cu, cw), (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        self.z0 = z0   # posé sur un palier ou une marche

    def uw(self, x, y):
        return (self.c[0] + x * self.l[0] + y * self.f[0], self.c[1] + x * self.l[1] + y * self.f[1])

    def xyz(self, x, y, z):
        return P(*self.uw(x, y), ZF + self.z0 + z)

    def box(self, m, x0, x1, y0, y1, z0, z1):
        prism_uw(m, [self.uw(x0, y0), self.uw(x1, y0), self.uw(x1, y1), self.uw(x0, y1)], ZF + self.z0 + z0, ZF + self.z0 + z1)

    def lathe(self, m, x, y, z0, prof, n=12):
        lathe(m, *self.uw(x, y), ZF + self.z0 + z0, prof, n)

    def seg(self, m, a, b, r):
        seg3d(m, self.xyz(*a), self.xyz(*b), r)

    def fus(self, m, a, b, prof, n=10):
        fuseau(m, self.xyz(*a), self.xyz(*b), prof, n)

    def obstacle(self, x0, x1, y0, y1):
        obstacles.append([self.uw(x0, y0), self.uw(x1, y0), self.uw(x1, y1), self.uw(x0, y1)])

    def mur(self):
        """Repère « mur » vertical (s = x, d = y) pour les éléments plats (disques, ovales)."""
        me = self

        class F:
            @staticmethod
            def xyz(s, d, z):
                return me.xyz(s, d, z - ZF - me.z0)
        return F


def fuseau(mat, a, b, prof, n=10):
    """Solide de révolution autour du segment a→b (xyz) ; prof = [(t de 0 à 1, rayon)]."""
    a, b = Vector(a), Vector(b)
    t = b - a
    up = Vector((0, 0, 1)) if abs(t.normalized().z) < 0.95 else Vector((1, 0, 0))
    e1 = t.cross(up).normalized()
    e2 = t.cross(e1).normalized()
    bm = B(mat)
    loops = [[bm.verts.new(a + t * f + (e1 * math.cos(2 * math.pi * k / n) + e2 * math.sin(2 * math.pi * k / n)) * max(r, 1e-4))
              for k in range(n)] for f, r in prof]
    solid(bm, loops)


pied = [(0.025, 0), (0.02, 0.05), (0.03, 0.1), (0.022, 0.18), (0.03, 0.24)]


def siege(m, Lx, D, assise, dossier, bras, tissu="tissu_fleuri", bois="acajou", accotoirs=True, jupe=False):
    if jupe:  # chaise housée : housse jusqu'au sol
        m.box(tissu, -Lx / 2, Lx / 2, -D / 2, D / 2, 0.02, assise + 0.1)
    else:
        for x in (-Lx / 2 + 0.06, Lx / 2 - 0.06):
            for y in (-D / 2 + 0.06, D / 2 - 0.06):
                m.lathe(bois, x, y, 0, [(r, z * assise / 0.3) for r, z in pied], n=8)
        m.box(bois, -Lx / 2, Lx / 2, -D / 2, D / 2, assise - 0.06, assise)
        m.box(tissu, -Lx / 2 + 0.04, Lx / 2 - 0.04, -D / 2 + 0.06, D / 2 - 0.02, assise, assise + 0.1)
    if dossier:
        m.box(tissu, -Lx / 2 + 0.04, Lx / 2 - 0.04, -D / 2, -D / 2 + 0.08, assise, dossier)
        if not jupe:
            m.box(bois, -Lx / 2, Lx / 2, -D / 2 - 0.01, -D / 2 + 0.09, dossier, dossier + 0.04)
            for x in (-Lx / 2 + 0.02, Lx / 2 - 0.02):
                m.box(bois, x - 0.025, x + 0.025, -D / 2 - 0.01, -D / 2 + 0.04, assise, dossier + 0.04)
    if accotoirs:
        for sgn in (-1, 1):
            x = sgn * (Lx / 2 - 0.05)
            m.box(tissu, x - 0.05, x + 0.05, -D / 2, D / 2 - 0.08, assise, bras)
            m.box(bois, x - 0.06, x + 0.06, -D / 2, D / 2 - 0.04, bras, bras + 0.04)
    m.obstacle(-Lx / 2 - 0.05, Lx / 2 + 0.05, -D / 2 - 0.05, D / 2 + 0.05)


# ---------------------------------------------------------------- meubles 3D libres de droits (CC0, Poly Haven)
# Téléchargés par tools/fetch_models.py. Chacun remplace le meuble simplifié de même usage : même place, même
# encombrement (donc mêmes collisions), tissu recoloré à la teinte relevée sur les photos.
import numpy as np
from mathutils import Matrix, Vector

MODELES = ROOT / "data/raw/models"
# modèle : (règle du masque « tissu » dans la texture : clair / vert, dossier vers +y dans le fichier d'origine)
TISSU = {"ArmChair_01": "clair", "Sofa_01": "clair", "GreenChair_01": "vert"}
_sources = {}


def _source(mid, teinte):
    """Objet modèle (hors scène), une copie par teinte de tissu ; dossier ramené vers -y (arrière du meuble)."""
    key = (mid, teinte)
    if key in _sources:
        return _sources[key]
    if (mid, None) not in _sources:
        avant = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(MODELES / mid / f"{mid}.gltf"))
        obs = [o for o in bpy.data.objects if o not in avant and o.type == "MESH"]
        for o in [o for o in bpy.data.objects if o not in avant]:
            for c in o.users_collection:
                c.objects.unlink(o)
        me = obs[0].data.copy() if len(obs) == 1 else None
        if me is None:   # plusieurs morceaux : on les réunit dans un seul maillage
            import bmesh as _bm
            bm = _bm.new()
            for o in obs:
                t = o.data.copy()
                t.transform(o.matrix_world)
                bm.from_mesh(t)
            me = bpy.data.meshes.new(mid)
            bm.to_mesh(me)
            bm.free()
            for o in obs:
                for mt in o.data.materials:
                    if mt.name not in [x.name for x in me.materials]:
                        me.materials.append(mt)
        else:
            me.transform(obs[0].matrix_world)
        # dossier : côté des points hauts
        co = np.array([v.co[:] for v in me.vertices])
        zmax = co[:, 2].max()
        haut = co[co[:, 2] > co[:, 2].min() + 0.75 * (zmax - co[:, 2].min())]
        if mid in TISSU and haut[:, 1].mean() > co[:, 1].mean():
            me.transform(Matrix.Rotation(math.pi, 4, "Z"))
        _sources[(mid, None)] = me
    me = _sources[(mid, None)]
    if teinte and mid in TISSU:
        me = me.copy()
        for i, mt in enumerate(me.materials):
            me.materials[i] = _recolore(mt, TISSU[mid], teinte)
    _sources[key] = me
    return me


def _recolore(mt, regle, teinte):
    """Copie du matériau dont la texture de couleur a le tissu repeint à la teinte (le grain est gardé)."""
    m2 = mt.copy()
    m2.name = f"{mt.name}_{teinte}"
    nd = next((n for n in m2.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and "diff" in n.image.name.lower()), None)
    if nd is None:
        return m2
    img = nd.image
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(-1, 4)
    rgb = px[:, :3]
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    if regle == "clair":
        masque = np.clip((lum - 0.12) / 0.12, 0, 1)
    else:   # vert
        masque = np.clip((rgb[:, 1] - np.maximum(rgb[:, 0], rgb[:, 2]) - 0.005) / 0.02, 0, 1)
    sel = masque > 0.9
    moy = rgb[sel].mean(axis=0) if sel.any() else rgb.mean(axis=0)
    hx = C[teinte].lstrip("#")
    cible = np.array([int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4)], dtype=np.float32)
    cible = np.where(cible <= 0.04045, cible / 12.92, ((cible + 0.055) / 1.055) ** 2.4)   # sRGB → linéaire
    grain = (lum / max(float(moy @ np.array([0.2126, 0.7152, 0.0722])), 1e-3))[:, None]
    neuf = np.clip(cible[None, :] * grain, 0, 1)
    rgb[:] = rgb * (1 - masque[:, None]) + neuf * masque[:, None]
    im2 = bpy.data.images.new(f"{img.name}_{teinte}", w, h, alpha=False)
    im2.colorspace_settings.name = img.colorspace_settings.name
    im2.pixels.foreach_set(px.ravel())
    im2.file_format = "JPEG"   # enregistrée en JPEG : le glTF la garde en JPEG (4 fois plus léger qu'en PNG)
    dossier = ROOT / "data/processed/meubles"
    dossier.mkdir(parents=True, exist_ok=True)
    im2.filepath_raw = str(dossier / f"{im2.name}.jpg")
    im2.save()
    nd.image = im2
    return m2


def modele(m, mid, Lx, D, H, teinte=None, z=0.0, uniforme=False):
    """Pose le modèle mid dans le repère du meuble m, à l'encombrement Lx × D × H (m), base à z."""
    me = _source(mid, teinte)
    co = np.array([v.co[:] for v in me.vertices])
    mn, mx = co.min(axis=0), co.max(axis=0)
    sx, sy, sz = Lx / (mx[0] - mn[0]), D / (mx[1] - mn[1]), H / (mx[2] - mn[2])
    if uniforme:
        sx = sy = sz = min(sx, sy, sz)
    o0 = Vector(m.xyz(0, 0, z))
    ex, ey = Vector(m.xyz(1, 0, z)) - o0, Vector(m.xyz(0, 1, z)) - o0
    pose = Matrix(((ex.x, ey.x, 0, o0.x), (ex.y, ey.y, 0, o0.y), (0, 0, 1, o0.z), (0, 0, 0, 1)))
    centre = Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2]))
    ob = bpy.data.objects.new(f"{GROUPE[0]}_cc0_{mid}", me)
    ob.matrix_world = pose @ Matrix.Diagonal((sx, sy, sz, 1)) @ centre
    ob["cc0"] = mid
    col = bpy.data.collections.get("meubles_cc0") or bpy.data.collections.new("meubles_cc0")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    col.objects.link(ob)


def lumiere(m, x, y, z, i, d, piece):
    lumieres.append((m.xyz(x, y, z), i, d, piece))


def pendule(m, x, y, z):
    m.box("dore", x - 0.14, x + 0.14, y - 0.07, y + 0.07, z, z + 0.08)
    m.box("dore", x - 0.1, x + 0.1, y - 0.06, y + 0.06, z + 0.08, z + 0.38)
    m.lathe("dore", x, y, z + 0.38, [(0.08, 0), (0.05, 0.08), (0, 0.12)], n=8)
    m.box("porcelaine", x - 0.06, x + 0.06, y + 0.06, y + 0.065, z + 0.18, z + 0.3)


def candelabre(m, x, y, z, mtl="argent"):
    m.lathe(mtl, x, y, z, [(0.07, 0), (0.025, 0.04), (0.02, 0.3), (0.035, 0.34), (0, 0.36)], n=8)
    for k in (-1, 0, 1):
        m.seg(mtl, (x, y, z + 0.3), (x + 0.12 * k, y, z + 0.42 - 0.04 * abs(k)), 0.008)
        m.lathe("porcelaine", x + 0.12 * k, y, z + 0.42 - 0.04 * abs(k), [(0.012, 0), (0.012, 0.1), (0, 0.11)], n=6)


def cheminee(m, it, piece):
    st, L = it["style"], it["largeur"]
    if st == "cuisine":  # grande cheminée de pierre, hotte droite jusqu'au plafond
        D, Ho = 0.75, 1.45
        for sg in (-1, 1):
            m.box("pierre", sg * L / 2 - (0.35 if sg > 0 else 0) + (0 if sg > 0 else 0), sg * L / 2 + (0 if sg > 0 else 0.35), 0, D, 0, Ho)
        m.box("pierre", -L / 2, L / 2, 0, D, Ho, Ho + 0.45)
        m.box("pierre", -L / 2 - 0.05, L / 2 + 0.05, -0.0, D + 0.05, Ho + 0.45, Ho + 0.55)
        m.box("pierre", -L / 2 + 0.05, L / 2 - 0.05, 0, D - 0.15, Ho + 0.55, piece.H - 0.02)
        m.box("fonte", -L / 2 + 0.35, L / 2 - 0.35, 0, 0.02, 0, Ho)
        m.box("fonte", -L / 2 + 0.35, L / 2 - 0.35, 0, D - 0.05, 0.0, 0.02)
        for sg in (-1, 1):
            m.seg("fonte", (sg * 0.3, 0.35, 0.0), (sg * 0.3, 0.35, 0.3), 0.02)
            m.seg("fonte", (sg * 0.3, 0.1, 0.12), (sg * 0.3, 0.6, 0.12), 0.015)
        m.box("bois_clair", -0.35, 0.35, 0.2, 0.32, 0.12, 0.25)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.1)
        return
    mtl = {"marbre_noir": "marbre_noir", "marbre_blanc": "marbre_blanc", "marbre_breche": "marbre_breche", "boiserie": "moulure", "sculptee": "platre"}[st]
    D, Hm = 0.38, (1.25 if st == "sculptee" else 1.12)
    o = 0.28 if st != "sculptee" else 0.32  # largeur des jambages
    for sg in (-1, 1):
        x0, x1 = sorted((sg * L / 2, sg * (L / 2 - o)))
        m.box(mtl, x0, x1, 0, D, 0, Hm - 0.1)
        m.box(mtl, x0 - 0.02, x1 + 0.02, 0, D + 0.03, 0, 0.12)
    m.box(mtl, -L / 2 + o, L / 2 - o, 0, D, Hm - 0.36, Hm - 0.1)
    m.box("fonte", -L / 2 + o, L / 2 - o, 0, 0.03, 0, Hm - 0.36)
    m.box("fonte", -L / 2 + o, L / 2 - o, 0, D - 0.06, 0, 0.02)
    m.box(mtl, -L / 2 - 0.06, L / 2 + 0.06, 0, D + 0.06, Hm - 0.1, Hm)  # tablette
    ext = m.mur()
    ring(mtl, ext, 0, ZF + Hm - 0.36, (L / 2 - o) * 0.6, 0.1, 0.04, D, D + 0.02, 0, math.pi, n=10)  # chantournement
    m.box(mtl, -L / 2 - 0.2, L / 2 + 0.2, 0, 0.5, -0.0, 0.025)  # foyer (âtre)
    if st == "sculptee":  # trumeau sculpté jusqu'au plafond, médaillon
        top = piece.H - 0.05
        m.box(mtl, -L / 2 + 0.05, L / 2 - 0.05, 0, 0.18, Hm, top)
        for sg in (-1, 1):
            x0, x1 = sorted((sg * (L / 2 - 0.05), sg * (L / 2 - 0.3)))
            m.box(mtl, x0, x1, 0.18, 0.28, Hm, top - 0.25)
            m.lathe(mtl, (x0 + x1) / 2, 0.26, top - 0.3, [(0.12, 0), (0.15, 0.08), (0.15, 0.12)], n=10)
        m.box(mtl, -L / 2 - 0.02, L / 2 + 0.02, 0, 0.32, top - 0.25, top)
        cz = Hm + (top - 0.25 - Hm) / 2
        ring(mtl, ext, 0, ZF + cz, 0.55, 0.62, 0.1, 0.18, 0.3, n=28)
        extrude("toile", ext, ellipse(0, ZF + cz, 0.55, 0.62, n=28), 0.18, 0.2)
        for k in range(6):
            extrude("toile_ombre", ext, ellipse(-0.3 + 0.12 * k, ZF + cz - 0.1 + 0.06 * (k % 3), 0.08, 0.16, n=8), 0.2, 0.205)
        for k in range(10):  # rinceaux
            a = 2 * math.pi * k / 10
            m.lathe(mtl, 0.85 * math.cos(a) * 0.95, 0.3, cz + 0.75 * math.sin(a) - 0.06, [(0.06, 0), (0.08, 0.06), (0, 0.12)], n=6)
        for k in range(7):  # frise de la tablette
            m.box(mtl, -L / 2 + 0.2 + (L - 0.4) * k / 6 - 0.06, -L / 2 + 0.2 + (L - 0.4) * k / 6 + 0.06, D, D + 0.08, Hm - 0.3, Hm - 0.16)
        m.lathe("bronze", 0.3, 0.12, Hm, [(0.08, 0), (0.06, 0.1), (0.1, 0.18), (0, 0.22)], n=8)
    else:
        pendule(m, 0, 0.17, Hm)
        if st in ("marbre_breche", "marbre_blanc", "marbre_noir"):
            for sg in (-1, 1):
                candelabre(m, sg * (L / 2 - 0.15), 0.17, Hm, "argent" if st == "marbre_blanc" else "dore")
    m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.1)


def lustre_rouge(m, hb, n, H, piece):
    m.seg("laiton", (0, 0, hb + 0.5), (0, 0, H - 0.1), 0.012)
    m.lathe("laiton", 0, 0, hb, [(0.0, 0), (0.05, 0.03), (0.035, 0.14), (0.06, 0.28), (0.025, 0.42), (0.02, 0.52), (0, 0.55)], n=10)
    for k in range(n):
        a = 2 * math.pi * k / n
        x, y = 0.36 * math.cos(a), 0.36 * math.sin(a)
        m.seg("laiton", (0, 0, hb + 0.14), (x * 0.6, y * 0.6, hb + 0.02), 0.012)
        m.seg("laiton", (x * 0.6, y * 0.6, hb + 0.02), (x, y, hb + 0.1), 0.012)
        m.seg("laiton", (x, y, hb + 0.1), (x, y, hb + 0.2), 0.012)
        m.lathe("ampoule", x, y, hb + 0.16, [(0.0001, 0), (0.03, 0.02), (0.03, 0.06), (0, 0.08)], n=8)
        m.lathe("abat_jour", x, y, hb + 0.13, [(0.12, 0), (0.115, 0.012), (0.045, 0.13), (0.04, 0.15), (0, 0.155)], n=12)
    lumiere(m, 0, 0, hb + 0.2, 16, 11, piece)


def bougies(m, n, r, z, mtl, bas=0.0):
    for k in range(n):
        a = 2 * math.pi * k / n
        x, y = r * math.cos(a), r * math.sin(a)
        m.lathe(mtl, x, y, z - 0.03, [(0.04, 0), (0.05, 0.03), (0.02, 0.04)], n=8)
        m.lathe("porcelaine", x, y, z, [(0.014, 0), (0.014, 0.1 + bas), (0, 0.105 + bas)], n=6)
        m.lathe("ampoule", x, y, z + 0.1 + bas, [(0.0001, 0), (0.018, 0.02), (0, 0.06)], n=6)


def lustre_cristal(m, hb, H, piece):
    m.seg("dore", (0, 0, hb + 0.9), (0, 0, H - 0.05), 0.01)
    m.lathe("dore", 0, 0, hb, [(0.0001, 0), (0.05, 0.03), (0.04, 0.3), (0.07, 0.45), (0.03, 0.6), (0.02, 0.9)], n=10)
    for k in range(8):
        a = 2 * math.pi * k / 8
        x, y = 0.34 * math.cos(a), 0.34 * math.sin(a)
        m.seg("dore", (0, 0, hb + 0.4), (x * 0.7, y * 0.7, hb + 0.3), 0.01)
        m.seg("dore", (x * 0.7, y * 0.7, hb + 0.3), (x, y, hb + 0.42), 0.01)
    bougies(m, 8, 0.34, hb + 0.45, "dore")
    m.lathe("cristal", 0, 0, hb - 0.12, [(0.0001, 0), (0.12, 0.1), (0.3, 0.36), (0.33, 0.44), (0.22, 0.47), (0.12, 0.75), (0.2, 0.9), (0.05, 1.0), (0, 1.02)], n=14)
    for k in range(12):
        a = 2 * math.pi * (k + 0.5) / 12
        m.lathe("cristal", 0.38 * math.cos(a), 0.38 * math.sin(a), hb + 0.2, [(0.0001, 0), (0.02, 0.04), (0, 0.1)], n=6)
    lumiere(m, 0, 0, hb + 0.5, 15, 10, piece)


def lustre_fer(m, hb, H, piece):
    m.seg("fer", (0, 0, hb + 0.9), (0, 0, H - 0.05), 0.012)
    m.lathe("fer", 0, 0, hb - 0.2, [(0.0001, 0), (0.04, 0.05), (0.03, 0.35), (0.06, 0.5), (0.03, 0.75), (0.08, 0.95), (0.02, 1.1)], n=8)
    for k in range(6):
        a = 2 * math.pi * k / 6
        x, y = 0.42 * math.cos(a), 0.42 * math.sin(a)
        m.seg("fer", (0, 0, hb + 0.2), (x * 0.6, y * 0.6, hb + 0.0), 0.012)
        m.seg("fer", (x * 0.6, y * 0.6, hb + 0.0), (x, y, hb + 0.12), 0.012)
        m.seg("fer", (0, 0, hb + 0.75), (x * 0.4, y * 0.4, hb + 0.95), 0.008)
    m.lathe("fer", 0, 0, hb + 0.1, [(0.44, 0), (0.44, 0.015), (0.4, 0.02)], n=18)
    bougies(m, 6, 0.42, hb + 0.15, "fer", 0.04)
    lumiere(m, 0, 0, hb + 0.4, 13, 11, piece)


def lustre_laiton(m, hb, H, piece):
    # lustre de laiton à bougies (modèle CC0), même hauteur et même diamètre que le lustre simplifié
    modele(m, "Chandelier_03", 0.76, 0.76, 0.98, z=hb - 0.1, uniforme=True)
    m.seg("laiton", (0, 0, hb + 0.85), (0, 0, H + 0.4), 0.01)
    lumiere(m, 0, 0, hb + 0.3, 7, 9, piece)


def applique(m, z, style, piece):
    mtl = "fer" if style == "fer" else "dore"
    m.box(mtl, -0.05, 0.05, 0, 0.03, z - 0.2, z + 0.1)
    for k in (-1, 1):
        m.seg(mtl, (0, 0.03, z - 0.1), (k * 0.14, 0.18, z), 0.008)
        if style == "fer":
            m.lathe("abat_jour_clair", k * 0.14, 0.18, z + 0.04, [(0.07, 0), (0.05, 0.12), (0, 0.125)], n=10)
        else:
            m.lathe(mtl, k * 0.14, 0.18, z - 0.02, [(0.03, 0), (0.035, 0.02), (0.012, 0.03)], n=6)
            m.lathe("porcelaine", k * 0.14, 0.18, z, [(0.012, 0), (0.012, 0.09), (0, 0.095)], n=6)
            m.lathe("ampoule", k * 0.14, 0.18, z + 0.09, [(0.0001, 0), (0.016, 0.02), (0, 0.05)], n=6)
    lumiere(m, 0, 0.3, z, 2.5, 4.5, piece)


def tableau(m, it):
    w, h, z = it["largeur"], it["hauteur"], it["z"]
    t = it.get("teinte", "peinture_sombre")
    if it.get("ovale"):  # portrait ovale (ou rond) dans un cadre doré
        F = m.mur()
        cz = ZF + m.z0 + z
        ring("dore", F, 0, cz, w / 2, h / 2, 0.06, 0.0, 0.06, n=28)
        extrude(t, F, ellipse(0, cz, w / 2 - 0.05, h / 2 - 0.05, n=28), 0.0, 0.04)
        extrude("toile_ombre", F, ellipse(0, cz - h * 0.28, w * 0.28, h * 0.2, 0, math.pi, n=12), 0.04, 0.043)  # buste
        extrude("ivoire", F, ellipse(0, cz + h * 0.06, w * 0.11, h * 0.14, n=12), 0.04, 0.045)            # visage
        return
    cad = "cadre" if t == "gravure" else "dore"
    m.box(cad, -w / 2, w / 2, 0.02, 0.06, z - h / 2, z + h / 2)
    mar = 0.07 if t == "gravure" else 0.06
    m.box(t, -w / 2 + mar, w / 2 - mar, 0.06, 0.065, z - h / 2 + mar, z + h / 2 - mar)
    if t != "gravure" and w > 0.5:  # quelques formes sombres/claires pour suggérer le sujet
        F = m.mur()
        for k in range(3):
            x = -w / 4 + w / 4 * k
            extrude("peinture_ciel" if k == 1 else "toile_ombre", F, ellipse(x, ZF + z + (h * 0.1 if k == 1 else -h * 0.05), w * 0.1, h * 0.25, n=10), 0.065, 0.068)
    elif t == "gravure":
        F = m.mur()
        extrude("toile_ombre", F, ellipse(0, ZF + z - h * 0.05, w * 0.22, h * 0.18, n=8), 0.065, 0.067)


def item(p, it):
    t = it["type"]
    if "mur" in it:
        F = frame(p, it["mur"])
        cu, cw = F.uw(it["position"], it.get("ecart", 0.0))
        m = Meuble(cu, cw, ANG[it["mur"]], it.get("z0", 0.0))
    elif "centre" in it:
        m = Meuble(*it["centre"], it.get("angle", 0), it.get("z0", 0.0))
    else:
        m = None
    pid = p.id
    st = it.get("style")
    if t == "chaise":
        if st == "lyre":
            siege(m, 0.46, 0.44, 0.46, None, 0, "tapisserie", "noyer", False)
            for x in (-0.2, 0.2):
                m.box("noyer", x - 0.02, x + 0.02, -0.22, -0.18, 0.46, 0.95)
            m.box("noyer", -0.22, 0.22, -0.22, -0.18, 0.88, 0.95)
            ring("noyer", m.mur(), 0, ZF + 0.72, 0.1, 0.13, 0.02, -0.21, -0.19, n=12)
        elif st == "housse":
            siege(m, 0.48, 0.5, 0.47, 1.1, 0, "housse", "noyer", False, jupe=True)
            m.box("housse", -0.06, 0.06, -0.3, -0.24, 0.6, 0.85)  # nœud
        elif st == "louis15":
            siege(m, 0.5, 0.48, 0.45, 0.92, 0, "tissu_fleuri", "noyer", False)
        elif st == "medaillon":  # chaise de salon en acajou, assise de velours vert, dossier ajouré (PHOTO salon)
            siege(m, 0.46, 0.46, 0.46, None, 0, "velours_vert", "acajou", False)
            for x in (-0.2, 0.2):
                m.box("acajou", x - 0.02, x + 0.02, -0.23, -0.19, 0.46, 0.92)
            ring("acajou", m.mur(), 0, ZF + m.z0 + 0.8, 0.19, 0.12, 0.035, -0.23, -0.2, n=14)
            m.box("acajou", -0.18, 0.18, -0.23, -0.2, 0.6, 0.64)
        elif st == "paillee":
            for x in (-0.19, 0.19):
                for y in (-0.17, 0.17):
                    m.box("chene", x - 0.02, x + 0.02, y - 0.02, y + 0.02, 0, 0.44 if y > 0 else 0.95)
            m.box("paille", -0.2, 0.2, -0.18, 0.2, 0.42, 0.46)
            for z in (0.6, 0.75, 0.9):
                m.box("chene", -0.19, 0.19, -0.2, -0.16, z, z + 0.05)
            for z in (0.15,):
                m.box("chene", -0.19, 0.19, 0.15, 0.19, z, z + 0.03)
            m.obstacle(-0.25, 0.25, -0.25, 0.25)
        else:  # Louis XIII, haut dossier tapissé
            siege(m, 0.48, 0.48, 0.47, 1.05, 0, "tissu_olive", "noyer", False)
            m.box("noyer", -0.22, 0.22, -0.2, 0.2, 0.08, 0.12)
    elif t == "fauteuil":
        # modèles CC0 : fauteuil à dossier droit (Louis XIII) et bergère ; collisions identiques (siege)
        if st == "louis13":
            modele(m, "GreenChair_01", 0.66, 0.6, 1.12, "tapisserie")
            m.obstacle(-0.66 / 2 - 0.05, 0.66 / 2 + 0.05, -0.3 - 0.05, 0.3 + 0.05)
        elif st == "louis15":
            modele(m, "ArmChair_01", 0.64, 0.58, 1.02, "tissu_fleuri")
            m.obstacle(-0.64 / 2 - 0.05, 0.64 / 2 + 0.05, -0.29 - 0.05, 0.29 + 0.05)
        elif st == "beige":  # bergère de velours beige (PHOTO salon)
            modele(m, "ArmChair_01", 0.7, 0.66, 1.04, "velours_beige")
            m.obstacle(-0.7 / 2 - 0.05, 0.7 / 2 + 0.05, -0.33 - 0.05, 0.33 + 0.05)
        elif st == "crapaud":  # fauteuil crapaud capitonné, housse jusqu'au sol
            siege(m, 0.72, 0.68, 0.4, 0.88, 0.6, "velours_beige", "noyer", jupe=True)
            for x in (-0.15, 0.0, 0.15):
                for z in (0.62, 0.75):
                    m.box("noyer", x - 0.012, x + 0.012, -0.27, -0.25, z - 0.012, z + 0.012)
        else:
            modele(m, "ArmChair_01", 0.66, 0.62, 1.06, "tissu_fleuri")
            m.obstacle(-0.66 / 2 - 0.05, 0.66 / 2 + 0.05, -0.31 - 0.05, 0.31 + 0.05)
    elif t == "canape":
        tissu = {"louis13": "tapisserie", "louis15": "tissu_fleuri", "beige": "velours_beige"}.get(st, "tissu_fleuri")
        Lc = it["longueur"]
        modele(m, "Sofa_01", Lc, 0.85, 1.0, tissu)   # canapé CC0 à l'encombrement relevé
        m.obstacle(-Lc / 2 - 0.05, Lc / 2 + 0.05, -0.425 - 0.05, 0.425 + 0.05)
    elif t in ("banquette", "banc"):
        Lx = it["longueur"]
        siege(m, Lx, 0.46, 0.44, 0.9 if t == "banc" else None, 0.66, tissu="velours", accotoirs=False)
        for x in (-Lx / 2 + 0.04, Lx / 2 - 0.04):
            for y in (-0.19, 0.19):
                m.lathe("acajou", x, y, 0.44, [(0.025, 0), (0.035, 0.08), (0.02, 0.16), (0.03, 0.2), (0.03, 0.24)], n=8)
    elif t == "gueridon":
        modele(m, "round_wooden_table_01", 1.12, 1.12, 0.725)   # guéridon CC0
        m.obstacle(-0.55, 0.55, -0.55, 0.55)
    elif t in ("tapis_persan", "tapis_uni", "tapis_aubusson"):
        a, b = it["taille"][0] / 2, it["taille"][1] / 2   # a le long de u, b le long de w (angle 0)
        if t == "tapis_persan":
            m.box("tapis_bord", -b, b, -a, a, 0, 0.01)
            m.box(it.get("teinte", "tapis_persan"), -b + 0.2, b - 0.2, -a + 0.2, a - 0.2, 0, 0.013)
            for y in (-a * 0.55, 0, a * 0.55):
                prism_uw("tapis_bord", [m.uw(0, y - 0.35), m.uw(0.3, y), m.uw(0, y + 0.35), m.uw(-0.3, y)], ZF, ZF + 0.016)
        elif t == "tapis_uni":
            m.box("tapis_beige", -b, b, -a, a, 0, 0.012)
        else:  # Aubusson : champ rouge, bordure claire, médaillon et rinceaux
            m.box("aubusson_bord", -b, b, -a, a, 0, 0.01)
            m.box("aubusson", -b + 0.35, b - 0.35, -a + 0.35, a - 0.35, 0, 0.013)
            F = m
            prism_uw("aubusson_bord", [m.uw(0, -a * 0.45), m.uw(b * 0.45, 0), m.uw(0, a * 0.45), m.uw(-b * 0.45, 0)], ZF, ZF + 0.016)
            prism_uw("aubusson", [m.uw(0, -a * 0.3), m.uw(b * 0.3, 0), m.uw(0, a * 0.3), m.uw(-b * 0.3, 0)], ZF, ZF + 0.019)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    prism_uw("aubusson_bord", [m.uw(sx * (b - 0.35), sy * (a - 0.35)), m.uw(sx * (b - 0.95), sy * (a - 0.35)), m.uw(sx * (b - 0.35), sy * (a - 0.95))], ZF, ZF + 0.016)
    elif t == "chemin":
        a, b = it["taille"][0] / 2, it["taille"][1] / 2
        if it.get("uni"):
            m.box(it.get("teinte", "chemin"), -b, b, -a, a, 0, 0.012)
        else:
            m.box("chemin", -b, b, -a, a, 0, 0.01)
            n = 5
            for k in range(n):
                y = -a + (2 * a) * (k + 0.5) / n
                prism_uw("chemin_motif", [m.uw(0, y - 0.38), m.uw(-b + 0.12, y), m.uw(0, y + 0.38), m.uw(b - 0.12, y)], ZF, ZF + 0.014)
    elif t == "vitrine":
        Lx, D, Hv = it["longueur"], 0.45, 1.95
        fond = "noyer" if it.get("contenu") == "argent" else "vitrine_fond"
        m.box("acajou", -Lx / 2, Lx / 2, -D / 2, D / 2, 0, 0.3) if "mur" not in it else m.box("acajou", -Lx / 2, Lx / 2, 0, D, 0, 0.3)
        y0 = -D / 2 if "mur" not in it else 0
        m.box(fond, -Lx / 2, Lx / 2, y0, y0 + 0.04, 0.3, Hv)
        for x in (-Lx / 2, Lx / 2 - 0.05, -0.025):
            m.box("acajou", x, x + 0.05, y0, y0 + D, 0.3, Hv)
        m.box("acajou", -Lx / 2 - 0.04, Lx / 2 + 0.04, y0, y0 + D + 0.04, Hv, Hv + 0.1)
        for z in (0.75, 1.2, 1.6):
            m.box("acajou", -Lx / 2, Lx / 2, y0, y0 + D - 0.03, z - 0.02, z)
            for k in range(5):
                x = -Lx / 2 + 0.15 + (Lx - 0.3) * k / 4
                mm = "argent" if fond == "noyer" else "porcelaine"
                if k % 2:
                    m.lathe(mm, x, y0 + D / 2 - 0.03, z, [(0.05, 0), (0.06, 0.08), (0.04, 0.14), (0, 0.16)], n=8)
                else:
                    F = m.mur()
                    extrude(mm, F, ellipse(x, ZF + z + 0.12, 0.1, 0.1, n=12), y0 + 0.05, y0 + 0.07)
        if fond == "noyer":
            for sg in (-1, 1):
                candelabre(m, sg * 0.4, y0 + D / 2, Hv + 0.1)
            m.lathe("argent", 0, y0 + D / 2, Hv + 0.1, [(0.18, 0), (0.2, 0.06), (0.12, 0.1), (0, 0.12)], n=12)
        m.obstacle(-Lx / 2 - 0.05, Lx / 2 + 0.05, y0 - 0.05 if "mur" not in it else 0, y0 + D + 0.05)
    elif t == "porte_queues":
        m.box("acajou", -0.3, 0.3, -0.15, -0.1, 0.1, 1.55)
        for k in range(7):
            x = -0.24 + 0.08 * k
            m.seg("palissandre", (x, -0.02, 0.0), (x * 0.9, -0.1, 1.5), 0.012)
        m.obstacle(-0.35, 0.35, -0.15, 0.1)
    elif t == "lampe":
        m.lathe("acajou", 0, 0, 0, [(0.2, 0), (0.2, 0.03), (0.04, 0.06), (0.04, 0.62), (0.26, 0.64), (0.26, 0.68), (0, 0.69)], n=12)
        m.lathe("porcelaine", 0, 0, 0.69, [(0.08, 0), (0.1, 0.1), (0.05, 0.22), (0.02, 0.32), (0, 0.33)], n=10)
        m.lathe("abat_jour_clair", 0, 0, 0.92, [(0.2, 0), (0.12, 0.24), (0, 0.25)], n=14)
        m.obstacle(-0.27, 0.27, -0.27, 0.27)
        lumiere(m, 0, 0, 1.0, 2.5, 4, pid)
    elif t == "selle":
        m.box("acajou", -0.18, 0.18, -0.18, 0.18, 0.95, 0.99)
        m.box("acajou", -0.15, 0.15, -0.15, 0.15, 0.45, 0.48)
        for x in (-0.15, 0.13):
            for y in (-0.15, 0.13):
                m.box("acajou", x, x + 0.025, y, y + 0.025, 0, 0.99)
        m.lathe("porcelaine", 0, 0, 0.99, [(0.06, 0), (0.13, 0.06), (0.12, 0.14), (0.04, 0.17), (0.03, 0.2), (0, 0.21)], n=12)
        m.obstacle(-0.22, 0.22, -0.22, 0.22)
    elif t == "billard":
        L, W, HT = it["longueur"], it["largeur"], it["hauteur"]
        m.box("palissandre", -W / 2, W / 2, -L / 2, L / 2, 0.55, 0.77)
        m.box("palissandre", -W / 2 - 0.02, W / 2 + 0.02, -L / 2 - 0.02, L / 2 + 0.02, 0.5, 0.56)
        for x0, x1, y0, y1 in ((-W / 2, W / 2, -L / 2, -L / 2 + 0.14), (-W / 2, W / 2, L / 2 - 0.14, L / 2),
                               (-W / 2, -W / 2 + 0.14, -L / 2, L / 2), (W / 2 - 0.14, W / 2, -L / 2, L / 2)):
            m.box("palissandre", x0, x1, y0, y1, 0.77, HT)
        m.box("tapis_billard", -W / 2 + 0.14, W / 2 - 0.14, -L / 2 + 0.14, L / 2 - 0.14, 0.7, 0.79)
        for x0, x1, y0, y1 in ((-W / 2 + 0.14, W / 2 - 0.14, -L / 2 + 0.14, -L / 2 + 0.19), (-W / 2 + 0.14, W / 2 - 0.14, L / 2 - 0.19, L / 2 - 0.14),
                               (-W / 2 + 0.14, -W / 2 + 0.19, -L / 2 + 0.14, L / 2 - 0.14), (W / 2 - 0.19, W / 2 - 0.14, -L / 2 + 0.14, L / 2 - 0.14)):
            m.box("tapis_billard", x0, x1, y0, y1, 0.79, HT - 0.01)
        for k in range(1, 8):
            y = -L / 2 + L * k / 8
            for x in (-W / 2 + 0.07, W / 2 - 0.07):
                m.box("ivoire", x - 0.012, x + 0.012, y - 0.012, y + 0.012, HT, HT + 0.003)
        for x in (-W / 2, W / 2):
            for y in (-L / 2, L / 2):
                m.box("laiton", x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0.58, 0.74)
        leg = [(0.065, 0), (0.055, 0.06), (0.08, 0.16), (0.07, 0.3), (0.095, 0.4), (0.1, 0.5)]
        for x in (-W / 2 + 0.16, W / 2 - 0.16):
            for y in (-L / 2 + 0.2, 0, L / 2 - 0.2):
                m.lathe("palissandre", x, y, 0, leg, n=10)
        bille = [(0.0001, 0)] + [(0.0305 * math.sin(math.pi * k / 6), 0.0305 * (1 - math.cos(math.pi * k / 6))) for k in range(1, 6)] + [(0.0001, 0.061)]
        for x, y, c in ((0.15, -0.55, "porcelaine"), (-0.2, 0.35, "ivoire"), (0.3, 0.95, "rouge_bille")):
            m.lathe(c, x, y, 0.79, bille, n=10)
        m.obstacle(-W / 2 - 0.05, W / 2 + 0.05, -L / 2 - 0.05, L / 2 + 0.05)
    elif t == "lustre_rouge":
        lustre_rouge(m, it["bas"], it["bras"], p.H, pid)
    elif t == "applique_rouge":
        z = it["z"]
        for k in (-1, 0, 1):
            m.seg("laiton", (0, 0.02, z - 0.1), (k * 0.22, 0.2, z), 0.01)
            m.lathe("abat_jour", k * 0.22, 0.2, z, [(0.07, 0), (0.03, 0.09), (0, 0.1)], n=10)
        lumiere(m, 0, 0.4, z, 3, 5, pid)
    elif t == "lustre_cristal":
        lustre_cristal(m, it["bas"], p.H, pid)
    elif t == "lustre_fer":
        lustre_fer(m, it["bas"], p.H, pid)
    elif t == "lustre_laiton":
        lustre_laiton(m, it["bas"], p.H, pid)
    elif t == "suspensions":
        L, n, hb = it["longueur"], it["nombre"], it["bas"]
        m.seg("argent", (0, -L / 2 - 0.2, p.H - 0.5), (0, L / 2 + 0.2, p.H - 0.5), 0.012)
        for sg in (-1, 1):
            m.seg("argent", (0, sg * (L / 2 + 0.2), p.H - 0.5), (0, sg * (L / 2 + 0.2), p.H), 0.006)
        for k in range(n):
            y = -L / 2 + L * k / (n - 1)
            m.seg("argent", (0, y, hb + 0.12), (0, y, p.H - 0.5), 0.003)
            m.lathe("argent", 0, y, hb, [(0.0001, 0), (0.06, 0.02), (0.05, 0.08), (0.015, 0.14)], n=10)
            m.lathe("ampoule", 0, y, hb - 0.01, [(0.0001, 0), (0.035, 0.015), (0, 0.03)], n=8)
        for y in (-L / 4, L / 4):
            lumiere(m, 0, y, hb - 0.1, 6, 7, pid)
    elif t == "applique":
        applique(m, it["z"], st, pid)
    elif t == "cheminee":
        cheminee(m, it, p)
    elif t == "miroir":
        b, w, h = it["bas"], it["largeur"], it["hauteur"]
        cad = it.get("cadre", "dore")
        m.box(cad, -w / 2 - 0.08, w / 2 + 0.08, 0.0, 0.05, b - 0.08, b + h + 0.08)
        m.box("miroir", -w / 2, w / 2, 0.05, 0.055, b, b + h)
        F = m.mur()
        ring(cad, F, 0, ZF + b + h, w / 2 * 0.6, 0.18, 0.06, 0.0, 0.06, 0, math.pi, n=12)
        if cad == "dore":
            m.lathe("dore", 0, 0.05, b + h + 0.25, [(0.06, 0), (0.09, 0.06), (0, 0.16)], n=8)
    elif t == "alcove":
        w, h = it["largeur"], it["hauteur"]
        F = m.mur()
        r = w / 2
        fbox("blanc_boiserie", F, -r - 0.18, -r, 0.0, 0.06, ZF + 0.14, ZF + h - r)
        fbox("blanc_boiserie", F, r, r + 0.18, 0.0, 0.06, ZF + 0.14, ZF + h - r)
        fbox("damas", F, -r, r, 0.045, 0.05, ZF + 1.0, ZF + h - r)
        extrude("damas", F, ellipse(0, ZF + h - r, r, r * 0.6, 0, math.pi, n=14) + [(-r, ZF + h - r)], 0.045, 0.05)
        ring("blanc_boiserie", F, 0, ZF + h - r, r, r * 0.6, 0.18, 0.0, 0.06, 0, math.pi, n=14)
        ring("gris_bleu", F, 0, ZF + h - r, r - 0.03, r * 0.6 - 0.03, 0.03, 0.06, 0.075, 0, math.pi, n=14)
        ring("gris_bleu", F, 0, ZF + h - r + 0.05, 0.12, 0.12, 0.04, 0.06, 0.09, n=12)
    elif t == "coffre":
        m.box("acajou", -0.5, 0.5, 0, 0.48, 0.0, 0.52)
        m.box("acajou", -0.52, 0.52, -0.01, 0.5, 0.52, 0.6)
        m.box("fer", -0.08, 0.08, 0.48, 0.5, 0.4, 0.52)
        m.obstacle(-0.55, 0.55, 0, 0.52)
    elif t == "buffet_sculpte":  # grand meuble sculpté à colonnes torses
        L, D, Hb = 1.35, 0.55, 2.35
        m.box("acajou", -L / 2, L / 2, 0, D - 0.05, 0.1, Hb - 0.15)
        m.box("acajou", -L / 2 - 0.04, L / 2 + 0.04, 0, D + 0.02, 0.0, 0.12)
        m.box("acajou", -L / 2 - 0.06, L / 2 + 0.06, 0, D + 0.04, Hb - 0.15, Hb)
        m.box("acajou", -L / 2 - 0.08, L / 2 + 0.08, 0, D + 0.07, 1.05, 1.13)
        F = m.mur()
        for za, zb in ((0.25, 0.95), (1.25, Hb - 0.3)):
            cadre(F, -L / 2 + 0.2, -0.04, ZF + za, ZF + zb, "noyer", 0.05, 0.03, D - 0.05)
            cadre(F, 0.04, L / 2 - 0.2, ZF + za, ZF + zb, "noyer", 0.05, 0.03, D - 0.05)
            extrude("noyer", F, ellipse(-L / 4 + 0.08, ZF + (za + zb) / 2, 0.12, 0.18, n=10), D - 0.05, D - 0.02)
            extrude("noyer", F, ellipse(L / 4 - 0.08, ZF + (za + zb) / 2, 0.12, 0.18, n=10), D - 0.05, D - 0.02)
        for x in (-L / 2 + 0.07, L / 2 - 0.07):  # colonnes torses
            for z0, z1 in ((0.12, 1.05), (1.13, Hb - 0.15)):
                prof = [(0.05 + 0.02 * (k % 2), (z1 - z0) * k / 12) for k in range(13)]
                m.lathe("acajou", x, D - 0.02, z0, prof, n=8)
        m.box("acajou", -0.35, 0.35, 0, 0.3, Hb, Hb + 0.25)
        m.obstacle(-L / 2 - 0.1, L / 2 + 0.1, 0, D + 0.1)
    elif t == "tableau":
        tableau(m, it)
    elif t == "gravure":
        tableau(m, dict(it, teinte="gravure"))
    elif t == "assiette":
        F = m.mur()
        z = ZF + it["z"]
        extrude("cabochon", F, ellipse(0, z, 0.25, 0.25, n=20), 0.02, 0.035)
        extrude("porcelaine", F, ellipse(0, z, 0.21, 0.21, n=20), 0.035, 0.04)
        extrude("cabochon", F, ellipse(0, z, 0.07, 0.07, n=10), 0.04, 0.043)
    elif t == "statue":
        m.box("noyer", -0.2, 0.2, 0.05, 0.45, 0, 0.75)
        m.lathe("statue_bois", 0, 0.25, 0.75, [(0.17, 0), (0.16, 0.3), (0.12, 0.6), (0.13, 0.8), (0.09, 0.95), (0.07, 1.0), (0.08, 1.08), (0.06, 1.15), (0, 1.18)], n=10)
        m.obstacle(-0.25, 0.25, 0.0, 0.5)
    elif t == "table_basse":
        for x in (-0.38, 0.38):
            for y in (-0.25, 0.25):
                m.lathe("noyer", x, y, 0, [(0.03, 0), (0.04, 0.1), (0.025, 0.25), (0.04, 0.4), (0.025, 0.55), (0.035, 0.65)], n=8)
        m.box("noyer", -0.45, 0.45, -0.3, 0.3, 0.65, 0.7)
        m.box("tapisserie", -0.47, 0.47, -0.32, 0.32, 0.7, 0.72)
        m.box("noyer", -0.4, 0.4, -0.26, 0.26, 0.1, 0.13)
        m.obstacle(-0.5, 0.5, -0.35, 0.35)
    elif t == "banc_pierre":
        L = it["longueur"]
        m.box("pierre", -0.25, 0.25, -L / 2, L / 2, 0, 0.42)
        m.box("pierre", -0.28, 0.28, -L / 2 - 0.03, L / 2 + 0.03, 0.42, 0.48)
        m.obstacle(-0.3, 0.3, -L / 2 - 0.05, L / 2 + 0.05)
    elif t == "cuisiniere":  # piano de cuisson
        L, D = 1.4, 0.68
        m.box("fonte", -L / 2, L / 2, 0, D, 0.08, 0.92)
        m.box("argent", -L / 2, L / 2, 0, D, 0.0, 0.08)
        m.box("fonte", -L / 2 - 0.02, L / 2 + 0.02, 0, D + 0.02, 0.92, 0.95)
        for x in (-0.45, -0.15, 0.15, 0.45):
            for y in (0.2, 0.48):
                m.lathe("fer", x, y, 0.95, [(0.09, 0), (0.09, 0.012), (0.05, 0.02)], n=10)
        F = m.mur()
        for x0 in (-L / 2 + 0.06, 0.04):
            fbox("argent", F, x0, x0 + L / 2 - 0.1, D, D + 0.01, ZF + 0.2, ZF + 0.7)
            fbox("fonte", F, x0 + 0.06, x0 + L / 2 - 0.16, D + 0.01, D + 0.015, ZF + 0.28, ZF + 0.6)
        m.seg("laiton", (-L / 2, D + 0.08, 0.82), (L / 2, D + 0.08, 0.82), 0.015)
        m.box("fonte", -L / 2, L / 2, 0, 0.08, 0.95, 1.45)
        m.lathe("peinture_rouge", -0.4, 0.35, 0.95, [(0.07, 0), (0.08, 0.1), (0.05, 0.22), (0.07, 0.3), (0, 0.33)], n=8)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.12)
    elif t == "vaisselier":
        L = it["longueur"]
        D = 0.55
        m.box("bois_clair", -L / 2, L / 2, 0, D, 0.08, 0.9)
        m.box("noyer", -L / 2, L / 2, 0, D - 0.04, 0.0, 0.08)
        m.box("marbre_breche", -L / 2 - 0.03, L / 2 + 0.03, 0, D + 0.03, 0.9, 0.94)
        F = m.mur()
        n = 4
        for k in range(n):
            x0 = -L / 2 + L * k / n
            cadre(F, x0 + 0.06, x0 + L / n - 0.06, ZF + 0.15, ZF + 0.82, "noyer", 0.05, 0.02, D)
            fbox("laiton", F, x0 + L / n / 2 - 0.02, x0 + L / n / 2 + 0.02, D, D + 0.04, ZF + 0.6, ZF + 0.68)
        # étagères peintes et batterie de cuivres
        for x in (-L / 2 + 0.04, L / 2 - 0.04):
            m.box("vaisselier", x - 0.04, x + 0.04, 0, 0.32, 1.55, 2.75)
        for z in (1.55, 2.05, 2.7):
            m.box("vaisselier", -L / 2, L / 2, 0, 0.32 if z > 1.6 else 0.2, z, z + 0.04)
        m.box("vaisselier", -L / 2, L / 2, 0, 0.02, 1.55, 2.75)
        for k in range(9):
            x = -L / 2 + 0.2 + (L - 0.4) * k / 8
            r = 0.09 + 0.05 * ((k * 7) % 3) / 2
            extrude("cuivre", F, ellipse(x, ZF + 1.95 - r - 0.05, r, r, n=12), 0.03, 0.05)
            fbox("cuivre", F, x - 0.012, x + 0.012, 0.03, 0.04, ZF + 1.95 - 0.05, ZF + 2.0)
        for k in range(5):
            x = -L / 2 + 0.3 + (L - 0.6) * k / 4
            m.lathe("cuivre", x, 0.18, 2.09, [(0.11, 0), (0.13, 0.06), (0.12, 0.13), (0.0, 0.13)], n=10)
        for k in range(3):
            x = -L / 2 + 0.5 + (L - 1.0) * k / 2
            m.box("cuivre", x - 0.3, x + 0.3, 0.06, 0.26, 2.74, 2.92)
        for k in range(6):  # bouteilles et lampes posées
            x = -L / 2 + 0.25 + (L - 0.5) * k / 5
            m.lathe("vitrail_rouge" if k == 1 else "peinture_ciel", x, 0.3, 0.94, [(0.04, 0), (0.04, 0.2), (0.015, 0.27), (0, 0.29)], n=6)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.1)
    elif t == "grande_table":
        L, W = it["longueur"], it["largeur"]
        m.box("bois_clair", -L / 2, L / 2, -W / 2, W / 2, 0.72, 0.78)
        for x in (-L / 2 + 0.15, L / 2 - 0.15):
            for y in (-W / 2 + 0.1, W / 2 - 0.1):
                m.box("bois_clair", x - 0.04, x + 0.04, y - 0.04, y + 0.04, 0, 0.72)
        m.box("bois_clair", -L / 2 + 0.15, L / 2 - 0.15, -0.03, 0.03, 0.15, 0.22)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, -W / 2 - 0.05, W / 2 + 0.05)
    elif t == "table_ovale":
        L, W = it["longueur"], it["largeur"]
        Fm = m.mur()
        bm = B("nappe")
        pts = [(L / 2 * math.cos(2 * math.pi * k / 24), W / 2 * math.sin(2 * math.pi * k / 24)) for k in range(24)]
        lo = [bm.verts.new(m.xyz(x * 1.06, y * 1.12, 0.45)) for x, y in pts]
        mid = [bm.verts.new(m.xyz(x * 1.06, y * 1.12, 0.74)) for x, y in pts]
        hi = [bm.verts.new(m.xyz(x, y, 0.77)) for x, y in pts]
        solid(bm, [lo, mid, hi])
        for x in (-L / 2 + 0.35, L / 2 - 0.35):
            for y in (-0.25, 0.25):
                m.lathe("acajou", x, y, 0, [(0.035, 0), (0.03, 0.2), (0.05, 0.3), (0.03, 0.45)], n=8)
        m.lathe("porcelaine", 0, 0, 0.77, [(0.1, 0), (0.15, 0.05), (0.14, 0.13), (0.1, 0.16), (0.03, 0.2), (0, 0.22)], n=12)
        m.obstacle(-L / 2 * 1.06, L / 2 * 1.06, -W / 2 * 1.12, W / 2 * 1.12)
    elif t == "cerf":
        z = it["z"]
        F = m.mur()
        extrude("chene", F, ellipse(0, ZF + z, 0.22, 0.3, n=14), 0.0, 0.05)
        m.box("statue_bois", -0.08, 0.08, 0.05, 0.3, z - 0.15, z + 0.08)
        m.box("statue_bois", -0.06, 0.06, 0.25, 0.48, z - 0.25, z - 0.08)
        for sg in (-1, 1):
            pts = [(sg * 0.06, 0.12, z + 0.08), (sg * 0.18, 0.12, z + 0.3), (sg * 0.24, 0.1, z + 0.55), (sg * 0.2, 0.1, z + 0.75)]
            for a_, b_ in zip(pts, pts[1:]):
                m.seg("ivoire", a_, b_, 0.018)
            for q in pts[1:3]:
                m.seg("ivoire", q, (q[0] - sg * 0.08, q[1] + 0.02, q[2] + 0.16), 0.012)
            m.box("statue_bois", sg * 0.08 - 0.03, sg * 0.08 + 0.03, 0.2, 0.24, z, z + 0.12)
    elif t == "trophee":
        z = it["z"]
        m.box("acajou", -0.14, 0.14, 0.02, 0.08, z - 0.18, z + 0.12)
        for sgn in (-1, 1):
            pts = [(sgn * (0.1 + 0.06 * k), 0.1 + 0.015 * k, z + 0.012 * k * k - 0.01 * k) for k in range(7)]
            for a_, b_ in zip(pts, pts[1:]):
                m.seg("ivoire", a_, b_, 0.022 - 0.002 * abs(a_[0]) / 0.06)
    elif t == "table_jeu":
        for x in (-0.33, 0.33):
            for y in (-0.33, 0.33):
                m.seg("noyer", (x, y, 0.0), (x * 0.9, y * 0.9, 0.3), 0.022)
                m.seg("noyer", (x * 0.9, y * 0.9, 0.3), (x, y, 0.68), 0.022)
        m.box("noyer", -0.4, 0.4, -0.4, 0.4, 0.62, 0.7)
        m.box("table_jeu", -0.38, 0.38, -0.38, 0.38, 0.7, 0.72)
        if it.get("echiquier"):
            k = 0.07
            for i in range(8):
                for j in range(8):
                    if (i + j) % 2:
                        m.box("echiquier", -0.28 + i * k, -0.28 + (i + 1) * k, -0.28 + j * k, -0.28 + (j + 1) * k, 0.72, 0.722)
            m.box("echiquier", -0.3, 0.3, -0.3, -0.29, 0.72, 0.722)
        m.obstacle(-0.45, 0.45, -0.45, 0.45)
    elif t == "gaine":
        item_buste(m, it.get("objet"))
    elif t == "harpe":  # colonne à l'avant, caisse de résonance en biais, console courbe
        m.box("dore", -0.16, 0.16, -0.4, 0.28, 0.0, 0.1)
        m.lathe("dore", 0, 0.2, 0.1, [(0.045, 0), (0.035, 0.5), (0.04, 1.1), (0.03, 1.5), (0.07, 1.58), (0.05, 1.66), (0, 1.74)], n=8)
        m.seg("harpe", (0, 0.05, 0.16), (0, -0.42, 1.38), 0.07)
        m.seg("harpe", (0, 0.0, 0.16), (0, -0.4, 1.36), 0.1)
        pts = [(0, -0.44, 1.4), (0, -0.3, 1.52), (0, -0.12, 1.5), (0, 0.04, 1.58), (0, 0.2, 1.64)]
        for a_, b_ in zip(pts, pts[1:]):
            m.seg("dore", a_, b_, 0.03)
        for k in range(12):
            f = (k + 0.5) / 12
            y0, z0 = 0.03 - 0.45 * f, 0.18 + 1.2 * f
            yt = -0.42 + 0.6 * f
            zt = 1.42 + 0.2 * f
            m.seg("ivoire", (0, y0, z0), (0, yt * 0.98, zt - 0.04), 0.003)
        m.obstacle(-0.2, 0.2, -0.45, 0.3)
    elif t == "commode":
        L, D = 1.25, 0.55
        m.box("noyer", -L / 2, L / 2, 0, D - 0.05, 0.12, 0.86)
        m.box("noyer", -L / 2 + 0.05, L / 2 - 0.05, D - 0.05, D, 0.2, 0.8)
        for x in (-L / 2 + 0.05, L / 2 - 0.05):
            m.seg("noyer", (x, D - 0.1, 0.0), (x, D - 0.03, 0.4), 0.03)
        m.box("marbre_breche", -L / 2 - 0.03, L / 2 + 0.03, 0, D + 0.04, 0.86, 0.9)
        F = m.mur()
        for z in (0.32, 0.62):
            fbox("dore", F, -L / 2 + 0.2, L / 2 - 0.2, D, D + 0.01, ZF + z - 0.005, ZF + z + 0.005)
            for x in (-0.3, 0.3):
                fbox("dore", F, x - 0.06, x + 0.06, D, D + 0.03, ZF + z + 0.05, ZF + z + 0.09)
        if it.get("objet") == "bronze":
            m.box("noyer", -0.3, 0.3, 0.12, 0.42, 0.9, 1.0)
            m.lathe("bronze", 0, 0.27, 1.0, [(0.06, 0), (0.05, 0.25), (0.07, 0.35), (0.04, 0.5), (0, 0.55)], n=8)
            m.seg("bronze", (0, 0.27, 1.3), (0.18, 0.3, 1.42), 0.02)
            m.seg("bronze", (0, 0.27, 1.2), (-0.12, 0.27, 1.05), 0.03)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.1)
    elif t == "autel":
        m.box("chene_clair", -0.78, 0.78, -0.38, 0.38, 0.9, 1.0)
        for x in (-0.55, 0.55):
            m.box("chene_clair", x - 0.15, x + 0.15, -0.28, 0.28, 0.0, 0.9)
        m.box("chene_clair", -0.4, 0.4, -0.1, 0.1, 0.05, 0.9)
        m.obstacle(-0.85, 0.85, -0.45, 0.45)
    elif t == "croix":
        z = it["z"]
        m.box("chene", -0.03, 0.03, 0.0, 0.05, z - 0.45, z + 0.35)
        m.box("chene", -0.22, 0.22, 0.0, 0.05, z + 0.08, z + 0.14)
    elif t == "icone":
        z = it["z"]
        m.box("chene", -0.17, 0.17, 0.0, 0.03, z - 0.22, z + 0.22)
        m.box("icone", -0.14, 0.14, 0.03, 0.035, z - 0.19, z + 0.19)
        F = m.mur()
        extrude("peinture_rouge", F, ellipse(0, ZF + z - 0.06, 0.08, 0.12, n=10), 0.035, 0.038)
        extrude("ivoire", F, ellipse(0, ZF + z + 0.09, 0.035, 0.045, n=8), 0.035, 0.039)
    elif t == "stalles":
        L = 1.25
        m.box("acajou", -L / 2, L / 2, 0, 0.08, 0, 1.25)
        m.box("acajou", -L / 2 - 0.03, L / 2 + 0.03, 0, 0.15, 1.25, 1.32)
        for x in (-L / 2, 0, L / 2):
            m.box("acajou", x - 0.04, x + 0.04, 0, 0.6, 0, 0.95)
            m.lathe("acajou", x, 0.55, 0.95, [(0.04, 0), (0.06, 0.05), (0, 0.1)], n=6)
        m.box("acajou", -L / 2, L / 2, 0.08, 0.55, 0.4, 0.46)
        m.box("acajou", -L / 2, L / 2, 0.5, 0.56, 0.0, 0.42)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, 0.65)
    elif t == "table_bougie":
        m.box("noyer", -0.25, 0.25, -0.2, 0.2, 0.68, 0.72)
        for x in (-0.21, 0.21):
            for y in (-0.16, 0.16):
                m.box("noyer", x - 0.02, x + 0.02, y - 0.02, y + 0.02, 0, 0.68)
        m.box("noyer", -0.21, 0.21, -0.16, 0.16, 0.1, 0.12)
        m.lathe("laiton", 0, 0, 0.72, [(0.07, 0), (0.07, 0.015), (0.02, 0.03), (0.02, 0.12), (0.04, 0.13)], n=8)
        m.lathe("porcelaine", 0, 0, 0.85, [(0.025, 0), (0.025, 0.22), (0, 0.23)], n=8)
        m.lathe("ampoule", 0, 0, 1.08, [(0.0001, 0), (0.015, 0.02), (0, 0.05)], n=6)
        m.obstacle(-0.3, 0.3, -0.25, 0.25)
    elif t == "marches":
        marches(it)
    elif t == "escalier":
        escalier(p, it)
    elif t == "cordon":
        (ua, wa), (ub, wb) = it["de"], it["a"]
        for u, w in ((ua, wa), (ub, wb)):
            lathe("laiton", u, w, ZF, [(0.12, 0), (0.12, 0.03), (0.03, 0.06), (0.025, 0.9), (0.045, 0.95), (0.0001, 1.0)], n=10)
        n = 8
        for k in range(n):  # corde de velours qui pend en chaînette
            f0, f1 = k / n, (k + 1) / n
            z0, z1 = 0.88 - 0.25 * 4 * f0 * (1 - f0), 0.88 - 0.25 * 4 * f1 * (1 - f1)
            seg3d("velours", P(ua + (ub - ua) * f0, wa + (wb - wa) * f0, ZF + z0), P(ua + (ub - ua) * f1, wa + (wb - wa) * f1, ZF + z1), 0.02)
    elif t == "statue_equestre":  # Louis XIV à cheval, bronze sombre, sur un socle de marbre noir (PHOTO palier)
        mb = it.get("socle", "marbre_breche")   # PHOTO palier : haut piédestal de brèche rouge mouluré, dalle noire
        m.box(mb, -0.34, 0.34, -0.66, 0.66, 0, 0.14)
        m.box(mb, -0.31, 0.31, -0.63, 0.63, 0.14, 0.22)
        m.box(mb, -0.27, 0.27, -0.58, 0.58, 0.22, 1.02)
        for y0, y1 in ((-0.5, 0.5),):
            fb = [(-0.271, y0, 0.32), (-0.271, y1, 0.92)]
            m.box("ombre_pierre" if mb != "marbre_noir" else mb, -0.275, 0.275, y0, y1, 0.31, 0.33)
            m.box("ombre_pierre" if mb != "marbre_noir" else mb, -0.275, 0.275, y0, y1, 0.91, 0.93)
        m.box(mb, -0.31, 0.31, -0.63, 0.63, 1.02, 1.1)
        m.box(mb, -0.34, 0.34, -0.66, 0.66, 1.1, 1.16)
        m.box("marbre_noir", -0.3, 0.3, -0.6, 0.6, 1.16, 1.2)
        b, z = "bronze_noir", 1.2
        m.box(b, -0.16, 0.16, -0.42, 0.42, z, z + 0.04)
        z += 0.04
        m.fus(b, (0, -0.33, z + 0.5), (0, 0.27, z + 0.54), [(0, 0.03), (0.07, 0.09), (0.3, 0.125), (0.7, 0.12), (0.93, 0.1), (1, 0.04)])  # corps
        m.fus(b, (0, 0.17, z + 0.55), (0, 0.36, z + 0.82), [(0, 0.085), (1, 0.05)])           # encolure
        m.fus(b, (0, 0.34, z + 0.84), (0, 0.53, z + 0.72), [(0, 0.05), (0.6, 0.045), (1, 0.028)])  # tête
        m.fus(b, (0, 0.3, z + 0.86), (0, 0.2, z + 0.64), [(0, 0.02), (1, 0.03)], 6)             # crinière
        m.fus(b, (0.02, 0.4, z + 0.88), (0.03, 0.41, z + 0.94), [(0, 0.015), (1, 0.003)], 6)    # oreilles
        m.fus(b, (-0.02, 0.4, z + 0.88), (-0.03, 0.41, z + 0.94), [(0, 0.015), (1, 0.003)], 6)
        pat = [(0, 0.045), (0.45, 0.03), (0.55, 0.032), (1, 0.022)]
        for x in (-0.07, 0.07):                                                                    # postérieurs
            m.fus(b, (x, -0.24, z + 0.5), (x, -0.32, z + 0.22), [(0, 0.07), (1, 0.035)], 8)
            m.fus(b, (x, -0.32, z + 0.22), (x, -0.28, z), pat, 8)
        m.fus(b, (-0.07, 0.18, z + 0.48), (-0.07, 0.2, z + 0.22), [(0, 0.06), (1, 0.032)], 8)   # antérieur posé
        m.fus(b, (-0.07, 0.2, z + 0.22), (-0.07, 0.21, z), pat, 8)
        m.fus(b, (0.07, 0.18, z + 0.48), (0.07, 0.34, z + 0.33), [(0, 0.06), (1, 0.032)], 8)    # antérieur levé
        m.fus(b, (0.07, 0.34, z + 0.33), (0.07, 0.33, z + 0.15), pat, 8)
        m.fus(b, (0, -0.36, z + 0.55), (0, -0.46, z + 0.2), [(0, 0.035), (0.5, 0.05), (1, 0.02)], 8)  # queue
        m.box("dore", -0.14, 0.14, -0.15, 0.12, z + 0.6, z + 0.64)                                 # tapis de selle
        for x in (-0.13, 0.13):                                                                    # cavalier : jambes
            m.fus(b, (x * 0.5, -0.04, z + 0.67), (x, 0.08, z + 0.55), [(0, 0.045), (1, 0.035)], 8)
            m.fus(b, (x, 0.08, z + 0.55), (x, 0.02, z + 0.36), [(0, 0.033), (1, 0.025)], 8)
        m.fus(b, (0, -0.04, z + 0.64), (0, -0.01, z + 0.96), [(0, 0.075), (0.45, 0.085), (1, 0.06)])  # buste en cuirasse
        m.lathe(b, 0, -0.01, z + 0.95, [(0.03, 0), (0.05, 0.03), (0.07, 0.08), (0.068, 0.14), (0.04, 0.18), (0.0001, 0.19)], n=12)  # tête et perruque
        m.fus(b, (0, -0.06, z + 0.98), (0, -0.07, z + 1.1), [(0, 0.05), (1, 0.03)], 8)            # boucles de la perruque
        m.fus(b, (0.06, -0.01, z + 0.9), (0.17, 0.14, z + 0.93), [(0, 0.03), (1, 0.022)], 8)     # bras tendu
        m.fus(b, (0.17, 0.14, z + 0.93), (0.25, 0.3, z + 0.99), [(0, 0.012), (1, 0.012)], 6)     # bâton de commandement
        m.fus(b, (-0.06, -0.01, z + 0.88), (-0.1, 0.12, z + 0.72), [(0, 0.03), (1, 0.022)], 8)   # bras tenant les rênes
        m.fus(b, (-0.1, 0.12, z + 0.72), (0, 0.42, z + 0.76), [(0, 0.006), (1, 0.006)], 4)       # rênes
        m.fus(b, (0, -0.08, z + 0.94), (0, -0.27, z + 0.56), [(0, 0.05), (0.6, 0.1), (1, 0.12)], 10)  # manteau flottant
        lumiere(m, 0, -1.2, 2.6, 2.5, 4, pid)
        m.obstacle(-0.36, 0.36, -0.68, 0.68)
    elif t == "colonne_candelabre":  # sellette-colonne (base et plateau noirs, fût de brèche) et candélabre de laiton à 3 bras (PHOTO palier)
        m.box("marbre_noir", -0.2, 0.2, -0.2, 0.2, 0, 0.12)
        m.box("marbre_breche", -0.17, 0.17, -0.17, 0.17, 0.12, 0.17)
        m.lathe("marbre_breche", 0, 0, 0.17, [(0.12, 0), (0.11, 0.05), (0.1, 0.9), (0.115, 0.95), (0.12, 0.98)], n=14)
        m.box("marbre_noir", -0.18, 0.18, -0.18, 0.18, 1.15, 1.2)
        z = 1.2
        m.lathe("laiton", 0, 0, z, [(0.09, 0), (0.09, 0.02), (0.03, 0.06), (0.018, 0.1), (0.035, 0.16), (0.015, 0.22), (0.015, 0.5), (0.03, 0.53), (0.0001, 0.56)], n=10)
        for k in (-1, 1):
            m.fus("laiton", (0, 0, z + 0.42), (k * 0.15, 0, z + 0.5), [(0, 0.012), (1, 0.012)], 6)
            m.fus("laiton", (k * 0.15, 0, z + 0.5), (k * 0.17, 0, z + 0.58), [(0, 0.012), (1, 0.012)], 6)
            m.lathe("laiton", k * 0.17, 0, z + 0.58, [(0.03, 0), (0.035, 0.02), (0.018, 0.05)], n=8)
            m.lathe("ivoire" if "ivoire" in C else "platre", k * 0.17, 0, z + 0.63, [(0.012, 0), (0.012, 0.12), (0.0001, 0.13)], n=8)
        m.lathe("laiton", 0, 0, z + 0.56, [(0.03, 0), (0.035, 0.02), (0.018, 0.05)], n=8)
        m.lathe("ivoire" if "ivoire" in C else "platre", 0, 0, z + 0.61, [(0.012, 0), (0.012, 0.12), (0.0001, 0.13)], n=8)
        m.obstacle(-0.22, 0.22, -0.22, 0.22)
    elif t == "armoire":  # grande armoire de chêne à deux portes moulurées et corniche
        L, D, Ha = it.get("longueur", 1.5), 0.62, it.get("hauteur", 2.5)
        bois = it.get("bois", "noyer")
        m.box(bois, -L / 2, L / 2, 0, D, 0.12, Ha - 0.18)
        m.box(bois, -L / 2 - 0.03, L / 2 + 0.03, 0, D + 0.03, 0.0, 0.14)
        m.box(bois, -L / 2 - 0.06, L / 2 + 0.06, 0, D + 0.07, Ha - 0.18, Ha - 0.08)
        m.box(bois, -L / 2 - 0.09, L / 2 + 0.09, 0, D + 0.1, Ha - 0.08, Ha)
        F = m.mur()
        z0 = ZF + m.z0
        for x0, x1 in ((-L / 2 + 0.08, -0.015), (0.015, L / 2 - 0.08)):
            cadre(F, x0, x1, z0 + 0.22, z0 + Ha - 0.3, bois, 0.05, 0.02, D)
            cadre(F, x0 + 0.1, x1 - 0.1, z0 + 0.35, z0 + 1.0, "chene", 0.035, 0.02, D + 0.02)
            cadre(F, x0 + 0.1, x1 - 0.1, z0 + 1.15, z0 + Ha - 0.45, "chene", 0.035, 0.02, D + 0.02)
        if it.get("diamants"):  # PHOTO palier : panneaux à pointes de diamant, corniche à denticules
            for x0, x1 in ((-L / 2 + 0.08, -0.015), (0.015, L / 2 - 0.08)):
                for za, zb in ((z0 + 0.39, z0 + 0.96), (z0 + 1.19, z0 + Ha - 0.49)):
                    xc, zc, rx, rz = (x0 + x1) / 2, (za + zb) / 2, (x1 - x0) / 2 - 0.14, (zb - za) / 2 - 0.02
                    extrude(bois, F, [(xc - rx, zc), (xc, zc - rz), (xc + rx, zc), (xc, zc + rz)], D + 0.02, D + 0.055)
                    extrude("ombre_bois" if "ombre_bois" in C else bois, F, [(xc - rx * 0.4, zc), (xc, zc - rz * 0.4), (xc + rx * 0.4, zc), (xc, zc + rz * 0.4)], D + 0.055, D + 0.065)
            n = int((L + 0.12) / 0.07)
            for k in range(n):
                x = -L / 2 - 0.06 + (L + 0.12) * (k + 0.5) / n
                fbox(bois, F, x - 0.018, x + 0.018, D + 0.07, D + 0.1, z0 + Ha - 0.16, z0 + Ha - 0.1)
        fbox("laiton", F, -0.06, -0.03, D, D + 0.03, z0 + 1.05, z0 + 1.2)
        fbox("laiton", F, 0.03, 0.06, D, D + 0.03, z0 + 1.05, z0 + 1.2)
        m.obstacle(-L / 2 - 0.1, L / 2 + 0.1, 0, D + 0.12)
    elif t == "lampadaire":  # lampadaire de laiton, abat-jour plissé
        m.lathe("laiton", 0, 0, 0, [(0.16, 0), (0.16, 0.025), (0.05, 0.05), (0.02, 0.1), (0.015, 1.35), (0.03, 1.38), (0.0001, 1.4)], n=12)
        m.lathe("abat_jour_clair", 0, 0, 1.3, [(0.22, 0), (0.21, 0.04), (0.13, 0.3), (0.0001, 0.31)], n=18)
        m.obstacle(-0.2, 0.2, -0.2, 0.2)
        lumiere(m, 0, 0, 1.4, 3, 5, pid)
    elif t == "cabinet_boulle":  # cabinet noir marqueté de laiton (Boulle)
        L, D = it.get("longueur", 1.0), 0.45
        m.box("boulle", -L / 2, L / 2, 0, D, 0.08, 1.05)
        m.box("dore", -L / 2 - 0.02, L / 2 + 0.02, 0, D + 0.02, 1.05, 1.08)
        m.box("marbre_noir", -L / 2 - 0.03, L / 2 + 0.03, 0, D + 0.03, 1.08, 1.11)
        for x in (-L / 2 + 0.05, L / 2 - 0.05):
            m.box("boulle", x - 0.04, x + 0.04, D - 0.08, D, 0, 0.1)
        F = m.mur()
        cadre(F, -L / 2 + 0.06, L / 2 - 0.06, ZF + 0.15, ZF + 0.98, "dore", 0.025, 0.012, D)
        extrude("dore", F, ellipse(0, ZF + 0.56, 0.16, 0.24, n=14), D, D + 0.008)
        extrude("boulle", F, ellipse(0, ZF + 0.56, 0.12, 0.2, n=14), D + 0.008, D + 0.01)
        m.lathe("porcelaine", -0.25, D / 2, 1.11, [(0.06, 0), (0.09, 0.1), (0.05, 0.22), (0.06, 0.28), (0.0001, 0.29)], n=10)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.08)
    elif t == "tele":  # télévision sur un meuble bas
        m.box("noyer", -0.45, 0.45, -0.2, 0.2, 0, 0.5)
        m.box("ecran", -0.08, 0.08, -0.05, 0.05, 0.5, 0.58)
        m.box("ecran", -0.52, 0.52, -0.03, 0.0, 0.58, 1.2)
        m.obstacle(-0.5, 0.5, -0.25, 0.25)
    elif t == "table_ronde":  # guéridon à nappe jaune et vase de fleurs (PHOTO salon)
        r = it.get("rayon", 0.6)
        m.lathe("nappe_jaune", 0, 0, 0, [(r + 0.02, 0), (r + 0.02, 0.02), (r, 0.72), (r, 0.75), (0.0001, 0.76)], n=28)
        m.lathe("porcelaine", 0, 0, 0.76, [(0.06, 0), (0.09, 0.08), (0.05, 0.2), (0.07, 0.26), (0.0001, 0.26)], n=10)
        for k in range(9):
            a = 2 * math.pi * k / 9
            rr = 0.06 + 0.1 * ((k * 5) % 3) / 2
            x, y, zz = rr * math.cos(a), rr * math.sin(a), 1.12 + 0.12 * ((k * 7) % 4) / 3
            m.seg("iris_feuille", (0, 0, 0.98), (x, y, zz), 0.008)
            m.lathe("fleur_rouge" if k % 3 else "porcelaine", x, y, zz - 0.04, [(0.0001, 0), (0.045, 0.03), (0.04, 0.07), (0.0001, 0.08)], n=8)
        m.obstacle(-r - 0.05, r + 0.05, -r - 0.05, r + 0.05)
    elif t == "piano":  # piano carré de palissandre, livres posés dessus
        L, D = 1.7, 0.75
        for x in (-L / 2 + 0.1, L / 2 - 0.1):
            for y in (-D / 2 + 0.08, D / 2 - 0.08):
                m.lathe("palissandre", x, y, 0, [(0.05, 0), (0.035, 0.1), (0.06, 0.3), (0.04, 0.5), (0.05, 0.6)], n=8)
        m.box("palissandre", -L / 2, L / 2, -D / 2, D / 2, 0.6, 0.88)
        m.box("palissandre", -L / 2 - 0.01, L / 2 + 0.01, -D / 2 - 0.01, D / 2 + 0.01, 0.88, 0.9)
        m.box("ivoire", -0.6, 0.45, D / 2 - 0.14, D / 2 - 0.01, 0.8, 0.83)
        for k in range(18):
            if k % 7 not in (2, 6):
                x = -0.6 + (1.05) * (k + 0.5) / 18
                m.box("fonte", x - 0.008, x + 0.008, D / 2 - 0.14, D / 2 - 0.06, 0.83, 0.845)
        for k, (c, h) in enumerate((("peinture_rouge", 0.05), ("tissu_olive", 0.04), ("cadre", 0.06), ("toile", 0.03), ("velours", 0.05))):
            x = 0.2 + 0.0 * k
            m.box(c, x - 0.15 + 0.02 * k, x + 0.12 - 0.01 * k, -0.2 + 0.015 * k, 0.1 - 0.01 * k, 0.9 + 0.05 * k, 0.9 + 0.05 * k + h)
        m.box("toile", -0.55, -0.25, -0.2, 0.05, 0.9, 0.95)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, -D / 2 - 0.05, D / 2 + 0.05)
    elif t == "bureau_dame":  # petit bureau de dame à papiers, devant la fenêtre
        L, D = 1.0, 0.55
        for x in (-L / 2 + 0.05, L / 2 - 0.05):
            for y in (0.05, D - 0.05):
                m.seg("acajou", (x, y, 0.0), (x * 0.95, y, 0.68), 0.022)
        m.box("acajou", -L / 2, L / 2, 0, D, 0.62, 0.75)
        m.box("tissu_olive", -L / 2 + 0.06, L / 2 - 0.06, 0.06, D - 0.04, 0.75, 0.755)
        m.box("acajou", -L / 2, L / 2, 0, 0.22, 0.75, 1.0)
        for k in range(4):
            m.box("porcelaine", -0.35 + 0.17 * k, -0.2 + 0.17 * k, 0.26 + 0.03 * k, 0.48, 0.755 + 0.004 * k, 0.758 + 0.004 * k)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.05)
    elif t == "radiateur":
        L = it.get("longueur", 1.0)
        for k in range(int(L / 0.06)):
            x = -L / 2 + 0.03 + 0.06 * k
            m.box("radiateur", x - 0.022, x + 0.022, 0.05, 0.16, 0.1, 0.72)
        m.box("radiateur", -L / 2, L / 2, 0.05, 0.16, 0.12, 0.16)
        m.obstacle(-L / 2, L / 2, 0, 0.2)
    elif t == "lustre_murano":  # lustre de verre ambré de Murano (PHOTO salon)
        hb, H = it["bas"], p.H
        m.seg("ambre", (0, 0, hb + 0.7), (0, 0, H - 0.05), 0.02)
        m.lathe("ambre", 0, 0, hb - 0.1, [(0.0001, 0), (0.06, 0.04), (0.04, 0.2), (0.1, 0.32), (0.05, 0.45), (0.08, 0.6), (0.03, 0.75)], n=12)
        for k in range(8):
            a = 2 * math.pi * k / 8
            x, y = 0.42 * math.cos(a), 0.42 * math.sin(a)
            m.seg("ambre", (0, 0, hb + 0.25), (x * 0.5, y * 0.5, hb + 0.05), 0.018)
            m.seg("ambre", (x * 0.5, y * 0.5, hb + 0.05), (x, y, hb + 0.2), 0.018)
            m.lathe("ambre", x, y, hb + 0.18, [(0.02, 0), (0.07, 0.08), (0.09, 0.16), (0.08, 0.17)], n=10)
            m.lathe("ampoule", x, y, hb + 0.22, [(0.0001, 0), (0.025, 0.02), (0.0001, 0.06)], n=6)
            xa, ya = 0.22 * math.cos(a + 0.4), 0.22 * math.sin(a + 0.4)
            m.seg("ambre", (xa, ya, hb + 0.65), (xa * 1.5, ya * 1.5, hb + 0.5), 0.012)  # feuilles de verre
        lumiere(m, 0, 0, hb + 0.3, 12, 9, pid)
    elif t == "piano_queue":  # piano à queue (PHOTO salon : premier meuble à gauche en entrant)
        bois = it.get("bois", "acajou")
        out = [(0.74, 0.0), (0.74, -1.55), (0.66, -1.82), (0.48, -2.0), (0.26, -2.04), (0.08, -1.93), (-0.06, -1.7),
               (-0.22, -1.38), (-0.42, -1.12), (-0.62, -0.92), (-0.74, -0.7), (-0.74, 0.0)]
        prism_uw(bois, [m.uw(x, y) for x, y in out], ZF + m.z0 + 0.66, ZF + m.z0 + 0.97)
        prism_uw(bois, [m.uw(x * 1.01, y * 1.005 + 0.002) for x, y in out], ZF + m.z0 + 0.97, ZF + m.z0 + 0.995)  # couvercle fermé
        m.box(bois, -0.74, 0.74, 0.0, 0.32, 0.66, 0.74)            # caisse du clavier
        m.box(bois, -0.74, -0.68, 0.0, 0.32, 0.74, 0.97)           # joues
        m.box(bois, 0.68, 0.74, 0.0, 0.32, 0.74, 0.97)
        m.box("ivoire", -0.66, 0.66, 0.1, 0.3, 0.74, 0.77)
        for k in range(36):
            if k % 7 not in (2, 6):
                x = -0.66 + 1.32 * (k + 0.5) / 36
                m.box("fonte", x - 0.008, x + 0.008, 0.16, 0.3, 0.77, 0.785)
        m.box(bois, -0.68, 0.68, 0.02, 0.1, 0.77, 0.97)            # pupitre replié
        for x, y in ((-0.62, 0.1), (0.62, 0.1), (0.5, -1.75)):
            m.lathe(bois, x, y, 0, [(0.05, 0), (0.06, 0.08), (0.045, 0.25), (0.07, 0.45), (0.05, 0.6), (0.07, 0.66)], n=10)
        m.box(bois, -0.06, 0.06, -0.1, 0.0, 0.08, 0.66)            # lyre et pédales
        m.box("laiton", -0.1, 0.1, 0.0, 0.08, 0.08, 0.1)
        for k, (c, h) in enumerate((("peinture_rouge", 0.05), ("toile", 0.06), ("cadre", 0.04))):   # livres
            m.box(c, 0.0 + 0.03 * k, 0.4 + 0.02 * k, -0.95 + 0.02 * k, -0.6 - 0.02 * k, 0.995 + 0.05 * k, 0.995 + 0.05 * k + h)
        m.box("toile", -0.55, -0.1, -0.5, -0.2, 0.995, 1.0)
        m.lathe("cristal", -0.3, -1.0, 0.995, [(0.06, 0), (0.08, 0.06), (0.05, 0.2), (0.06, 0.28), (0.0001, 0.28)], n=10)  # vase de roses
        for k in range(7):
            a = 2 * math.pi * k / 7
            x, y, zz = -0.3 + 0.09 * math.cos(a), -1.0 + 0.09 * math.sin(a), 1.4 + 0.08 * (k % 3)
            m.seg("iris_feuille", (-0.3, -1.0, 1.2), (x, y, zz), 0.008)
            m.lathe("fleur_rouge" if k % 3 else "porcelaine", x, y, zz - 0.05, [(0.0001, 0), (0.06, 0.04), (0.05, 0.09), (0.0001, 0.1)], n=8)
        m.box("velours_vert", -0.3, 0.3, 0.55, 0.9, 0.45, 0.52)   # banquette
        for x in (-0.27, 0.27):
            for y in (0.58, 0.87):
                m.box(bois, x - 0.02, x + 0.02, y - 0.02, y + 0.02, 0, 0.45)
        m.obstacle(-0.8, 0.8, -2.08, 0.95)
    elif t == "buffet_vitre":  # bas de buffet vitré (médaillons ovales), porcelaine dedans, objets dessus
        L, D, Hb = it.get("longueur", 1.6), 0.5, 0.95
        m.box("acajou", -L / 2, L / 2, 0, D, 0.08, Hb)
        m.box("acajou", -L / 2 - 0.03, L / 2 + 0.03, 0, D + 0.03, Hb, Hb + 0.04)
        F = m.mur()
        z0 = ZF + m.z0
        n = max(2, round(L / 0.8))
        for k in range(n):
            x = -L / 2 + L * (k + 0.5) / n
            ring("acajou", F, x, z0 + 0.52, L / n / 2 - 0.08, 0.32, 0.05, D, D + 0.02, n=18)
            extrude("vitrine_fond", F, ellipse(x, z0 + 0.52, L / n / 2 - 0.1, 0.3, n=18), D - 0.02, D - 0.01)
            for j in (-1, 0, 1):
                extrude("porcelaine", F, ellipse(x + 0.12 * j, z0 + 0.45 + 0.12 * (j % 2), 0.06, 0.06, n=10), D - 0.06, D - 0.04)
        for k, (x, obj) in enumerate(((-L / 2 + 0.25, "vase"), (-0.1, "bronze"), (L / 2 - 0.3, "vase"))):
            if obj == "vase":
                m.lathe("cabochon", x, D / 2, Hb + 0.04, [(0.06, 0), (0.1, 0.1), (0.07, 0.22), (0.05, 0.26), (0.07, 0.3), (0.0001, 0.3)], n=10)
            else:  # statuette de bronze
                m.box("noyer", x - 0.1, x + 0.1, D / 2 - 0.1, D / 2 + 0.1, Hb + 0.04, Hb + 0.1)
                m.fus("bronze_noir", (x, D / 2, Hb + 0.1), (x, D / 2, Hb + 0.5), [(0, 0.06), (0.4, 0.05), (0.75, 0.04), (1, 0.03)], 8)
                m.lathe("bronze_noir", x, D / 2, Hb + 0.5, [(0.0001, 0), (0.04, 0.03), (0.0001, 0.08)], n=8)
                m.seg("bronze_noir", (x, D / 2, Hb + 0.42), (x + 0.15, D / 2 + 0.05, Hb + 0.55), 0.012)
        m.obstacle(-L / 2 - 0.05, L / 2 + 0.05, 0, D + 0.08)
    elif t == "palier_intermediaire":
        palier_intermediaire(p, it)
    elif t == "tour_grenier":
        tour_grenier(p, it)
    else:
        print("type de meuble inconnu :", t)


def marches(it):
    """Emmarchement de pierre jusqu'à un palier (hall d'entrée) : rect = marches + palier, on monte vers « vers »."""
    u0, u1, w0, w1 = it["rect"]
    n, h, g, side = it.get("nombre", 3), it.get("hauteur", 0.15), it.get("giron", 0.3), it["vers"]
    L = u1 - u0
    zones = [(k * g, (k + 1) * g, h * (k + 1)) for k in range(n - 1)] + [((n - 1) * g, L, h * n)]
    for d0, d1, z in zones:
        r = (u1 - d1, u1 - d0, w0, w1) if side == "ouest" else (u0 + d0, u0 + d1, w0, w1)
        box_uw("pierre", *r, ZF, ZF + z)
        a_, b_ = (r[1] - 0.02, r[1]) if side == "ouest" else (r[0], r[0] + 0.02)   # nez de marche
        box_uw("joint_pierre", a_, b_, w0, w1, ZF + z - 0.03, ZF + z - 0.025)
        niveaux.append((rect(*r), ZF + z))


def item_buste(m, obj="buste"):
    pierre_ = "marbre_breche" if obj != "statue_noire" else "noyer"
    m.box(pierre_, -0.17, 0.17, -0.17, 0.17, 0, 0.08)
    m.box(pierre_, -0.13, 0.13, -0.13, 0.13, 0.08, 1.0)
    m.box(pierre_, -0.19, 0.19, -0.19, 0.19, 1.0, 1.06)
    if obj == "buste":
        m.lathe("platre", 0, 0, 1.06, [(0.1, 0), (0.24, 0.06), (0.22, 0.22), (0.1, 0.3), (0.07, 0.34), (0.11, 0.42), (0.12, 0.52), (0.09, 0.6), (0, 0.63)], n=12)
    elif obj == "vase":
        m.lathe("cabochon", 0, 0, 1.06, [(0.08, 0), (0.12, 0.08), (0.16, 0.25), (0.1, 0.42), (0.07, 0.48), (0.1, 0.52), (0, 0.52)], n=12)
        m.lathe("dore", 0, 0, 1.06, [(0.09, 0), (0.09, 0.04), (0, 0.04)], n=12)
    elif obj == "urne":  # urne de bronze sur piédouche (PHOTO vidéo du hall d'entrée)
        m.lathe("bronze", 0, 0, 1.06, [(0.07, 0), (0.05, 0.06), (0.08, 0.1), (0.15, 0.22), (0.13, 0.36), (0.09, 0.42), (0.12, 0.46), (0, 0.47)], n=12)
    elif obj == "statue_noire":
        m.lathe("bronze", 0, 0, 1.06, [(0.13, 0), (0.15, 0.15), (0.12, 0.3), (0.09, 0.38), (0.1, 0.46), (0.06, 0.5), (0, 0.53)], n=10)
    m.obstacle(-0.22, 0.22, -0.22, 0.22)


def escalier(p, it):
    """Grand escalier de pierre vers l'étage (non modélisé), au bout du hall d'entrée (VIDÉO) : il part du palier des
    3 marches, juste à droite de la porte, monte droit vers le nord le long d'un noyau de pierre, puis tourne vers le
    milieu du hall et disparaît derrière un mur. Repère local : x depuis le mur du bout (vers le milieu du hall), w.
    depart = u du mur du bout ; sens = +1 (bout ouest) ou -1 (bout est)."""
    u0, sg = it["depart"], it["sens"]
    wn, wd = p.w0, it["w_depart"]             # mur nord, bord du palier
    larg, z0 = it.get("largeur", 2.0), it.get("palier", 0.45)
    hm, g = 0.17, 0.3
    zt = p.H + 0.1                           # haut du noyau, relatif au plancher (sous l’étage)

    def bx(m, x0, x1, wa, wb, za, zb):
        ua, ub = sorted((u0 + sg * x0, u0 + sg * x1))
        box_uw(m, ua, ub, min(wa, wb), max(wa, wb), ZF + za, ZF + zb)
    n1 = int(round((wd - wn - 0.8) / g))      # volée droite
    for k in range(n1):
        z = z0 + hm * (k + 1)
        bx("pierre", 0, larg, wd - g * (k + 1), wd - g * k, 0, z)
        bx("joint_pierre", 0, larg, wd - g * k - 0.004, wd - g * k + 0.004, z - 0.05, z - 0.035)
    wp = wd - g * n1
    zp = z0 + hm * (n1 + 1)
    bx("pierre", 0, larg, wn, wp, 0, zp)       # palier haut
    xs = larg                                  # volée qui tourne vers le milieu du hall
    for j in range(3):
        z = zp + hm * (j + 1)
        bx("pierre", xs + g * j, xs + g * (j + 1), wn, wp - 0.05, 0, z)
        bx("joint_pierre", xs + g * j - 0.004, xs + g * j + 0.004, wn, wp - 0.05, z - 0.05, z - 0.035)
    xe = xs + 3 * g
    # noyau de pierre (à droite de la volée en montant), pilastre à son pied, mur où l'escalier disparaît
    bx("pierre", larg, larg + 0.6, wp - 0.05, wd, 0, zt)
    bx("pierre", larg - 0.05, larg + 0.65, wd - 0.12, wd + 0.02, 0, 3.0)
    bx("pierre", larg - 0.1, larg + 0.7, wd - 0.16, wd + 0.06, 2.85, 3.0)
    bx("pierre", xe, xe + 0.2, wn, wp + 0.2, 0, zt)
    bx("fonte", xe - 0.01, xe, wn + 0.1, wp - 0.12, zp + 3 * hm, 3.05)   # la suite de l'escalier, dans l'ombre
    for k in range(1, 7):                      # appareil de pierre sur les faces du noyau vues depuis le hall
        z = 0.3 + 0.44 * (k - 1)
        bx("joint_pierre", larg + 0.6, larg + 0.604, wp - 0.05, wd - 0.12, z - 0.006, z + 0.006)
        bx("joint_pierre", xe + 0.2, xe + 0.204, wn, wp + 0.2, z - 0.006, z + 0.006)
    # rampe de fer sur le noyau
    x = larg - 0.06
    seg3d("fer", P(u0 + sg * x, wd, ZF + z0 + 0.95), P(u0 + sg * x, wp, ZF + zp + 0.95), 0.02)
    # cordon au pied de l'escalier (si l'on ne peut pas monter)
    (ua, ub) = (u0 + sg * 0.2, u0 + sg * (larg - 0.2))
    for u in ((ua, ub) if it.get("cordon", True) else ()):
        lathe("laiton", u, wd + 0.12, ZF + z0, [(0.12, 0), (0.12, 0.03), (0.03, 0.06), (0.025, 0.9), (0.045, 0.95), (0.0001, 1.0)], n=10)
    for k in range(8 if it.get("cordon", True) else 0):
        f0, f1 = k / 8, (k + 1) / 8
        za, zb = 0.88 - 0.25 * 4 * f0 * (1 - f0), 0.88 - 0.25 * 4 * f1 * (1 - f1)
        seg3d("velours", P(ua + (ub - ua) * f0, wd + 0.12, ZF + z0 + za), P(ua + (ub - ua) * f1, wd + 0.12, ZF + z0 + zb), 0.02)
    if it.get("urne"):  # urne sur gaine au palier haut (VIDÉO)
        item_buste(Meuble(u0 + sg * 0.35, wn + 0.35, 90, zp), "urne")
    ua, ub = sorted((u0, u0 + sg * (xe + 0.2)))
    obstacles.append(rect(ua, ub, wn, wd + 0.05))

def palier_intermediaire(p, it):
    """Demi-palier où se rejoignent les deux escaliers, 5 marches plus bas que l'étage (famille) ; grande tapisserie
    au mur. rect = trémie (palier + marches), on monte vers la cour (w croissant)."""
    u0, u1, w0, w1 = it["rect"]
    n, g = it.get("marches", 5), 0.3
    zi = ZF + it["fond"]
    h = -it["fond"] / n
    ws = w1 - g * (n - 1)
    box_uw("dalle", u0, u1, w0, ws, zi - 0.15, zi)
    for k in range(1, n):
        a, b = ws + g * (k - 1), ws + g * k
        box_uw("pierre", u0, u1, a, b, zi - 0.15, zi + h * k)
        box_uw("ombre_pierre", u0, u1, a - 0.006, a, zi + h * (k - 1), zi + h * k - 0.025)   # contremarche dans l'ombre
        box_uw("dalle", u0, u1, a - 0.03, a + 0.01, zi + h * k - 0.025, zi + h * k)          # nez de marche
        niveaux.append((rect(u0, u1, a, b), zi + h * k))
    box_uw("ombre_pierre", u0, u1, w1 - 0.006, w1, zi + h * (n - 1), ZF - 0.025)
    box_uw("dalle", u0, u1, w1 - 0.03, w1 + 0.01, ZF - 0.025, ZF)
    box_uw("pierre", u0, u1, w0 - 0.3, w0, zi, ZF)   # mur nord sous le plancher de l'étage
    for ua, ub in ((u0 - 0.3, u0), (u1, u1 + 0.3)):  # joues des marches
        box_uw("pierre", ua, ub, it.get("joues", ws), w1, zi - 0.15, ZF)
    # grande tapisserie (verdure) sur le mur nord
    F = frame(p, "nord")
    a, b, z0, z1 = u0 + 0.25, u1 - 0.25, zi + 0.5, zi + 3.35
    fbox("verdure_bord", F, a, b, 0, 0.02, z0, z1)
    fbox("verdure", F, a + 0.2, b - 0.2, 0.02, 0.024, z0 + 0.2, z1 - 0.2)
    fbox("verdure_ciel", F, a + 0.2, b - 0.2, 0.024, 0.027, z1 - 0.2 - (z1 - z0) * 0.22, z1 - 0.2)
    for k in range(7):   # arbres
        x = a + 0.4 + (b - a - 0.8) * (k + 0.5) / 7 + (rng.random() - 0.5) * 0.2
        zt = z0 + 0.9 + 0.9 * rng.random()
        fbox("toile_ombre", F, x - 0.03, x + 0.03, 0.024, 0.028, z0 + 0.35, zt)
        extrude("verdure_clair" if k % 2 else "verdure_fonce", F, ellipse(x, zt + 0.25, 0.28 + 0.1 * rng.random(), 0.38, n=12), 0.028, 0.031)
    for k in range(9):   # feuillages au premier plan
        x = a + 0.3 + (b - a - 0.6) * k / 8
        extrude("verdure_fonce", F, ellipse(x, z0 + 0.3, 0.2, 0.14, n=10), 0.031, 0.034)
    extrude("verdure_clair", F, [(a + 1.5, z0 + 0.55), (a + 2.05, z0 + 0.55), (a + 2.1, z0 + 0.85), (a + 1.6, z0 + 0.9)], 0.031, 0.035)  # un cerf
    extrude("verdure_clair", F, ellipse(a + 2.12, z0 + 0.98, 0.06, 0.1, n=8), 0.031, 0.035)
    for k in range(int((b - a) / 0.3)):  # fleurs de la bordure
        x = a + 0.15 + 0.3 * k
        for zz in (z0 + 0.1, z1 - 0.1):
            extrude("iris_fleur" if k % 2 else "fleur_rouge", F, ellipse(x, zz, 0.05, 0.05, n=8), 0.02, 0.024)
    seg3d("laiton", F.xyz(a - 0.1, 0.06, z1 + 0.06), F.xyz(b + 0.1, 0.06, z1 + 0.06), 0.02)
    lumieres.append((P((u0 + u1) / 2, w0 + 1.4, zi + 2.4), 4, 6, p.id))


def tour_grenier(p, it):
    """Escalier de pierre vers le grenier (non modélisé), comme au rez-de-chaussée : une volée droite vers le nord
    le long du mur du bout, un noyau de pierre côté trémie ; dans le noyau, l'arrivée de l'escalier qui vient du
    rez-de-chaussée (sur le demi-palier). sens = +1 : volée côté u0 (bout ouest), -1 : côté u1 (bout est)."""
    u0, u1, w0, w1 = it["rect"]
    sg, fond = it["sens"], it.get("fond", 0.0)
    larg = (u1 - u0) - 0.6
    fu = (u0, u0 + larg) if sg > 0 else (u1 - larg, u1)
    nu = (u0 + larg, u1) if sg > 0 else (u0, u1 - larg)
    hm, g = 0.17, 0.3
    n = int((w1 - w0 - 0.3) / g)
    for k in range(n):
        z = hm * (k + 1)
        box_uw("pierre", *fu, w1 - g * (k + 1), w1 - g * k, ZF, ZF + z)
        box_uw("joint_pierre", *fu, w1 - g * k - 0.004, w1 - g * k + 0.004, ZF + z - 0.05, ZF + z - 0.035)
    wt = w1 - g * n
    box_uw("pierre", *fu, w0, wt, ZF, ZF + hm * n)
    box_uw("fonte", *fu, w0, w0 + 0.02, ZF + hm * n, ZF + hm * n + 2.3)   # la suite de l'escalier, dans l'ombre
    box_uw("pierre", *nu, w0, w1, ZF + fond, p.ZC + 0.3)                   # noyau
    uf = nu[1] if sg > 0 else nu[0]                                        # face du noyau côté trémie
    for k in range(1, 9):
        z = ZF + fond + 0.3 + 0.44 * (k - 1)
        box_uw("joint_pierre", uf - 0.002, uf + 0.002, w0, w1, z - 0.006, z + 0.006)
        box_uw("joint_pierre", *nu, w1, w1 + 0.004, z - 0.006, z + 0.006)
    seg3d("fer", P(nu[0] if sg > 0 else nu[1], w1, ZF + 0.95), P(nu[0] if sg > 0 else nu[1], wt, ZF + hm * n + 0.95), 0.02)  # rampe
    if it.get("descente") is not None:  # baie cintrée vers l'escalier qui descend au rez-de-chaussée
        wc, zb = it["descente"], ZF + fond
        ua, ub = sorted((uf, uf + sg * 0.012))
        poly = [(wc - 0.42, zb), (wc + 0.42, zb)] + ellipse(wc, zb + 1.75, 0.42, 0.3, 0, math.pi, n=10)[1:]

        class Fd:
            @staticmethod
            def xyz(s, d, z):
                return P(uf + sg * d, s, z)
        extrude("fonte", Fd, poly, 0.0, 0.012)
        ring("pierre", Fd, wc, zb + 1.75, 0.42, 0.3, 0.1, 0.0, 0.05, 0, math.pi, n=10)
        for wa in (wc - 0.52, wc + 0.42):
            box_uw("pierre", *sorted((uf, uf + sg * 0.05)), wa, wa + 0.1, zb, zb + 1.75)
    # cordon au pied de la volée (grenier non modélisé)
    ua, ub = fu[0] + 0.15, fu[1] - 0.15
    for u in (ua, ub):
        lathe("laiton", u, w1 + 0.12, ZF, [(0.12, 0), (0.12, 0.03), (0.03, 0.06), (0.025, 0.9), (0.045, 0.95), (0.0001, 1.0)], n=10)
    for k in range(8):
        f0, f1 = k / 8, (k + 1) / 8
        za, zb = 0.88 - 0.25 * 4 * f0 * (1 - f0), 0.88 - 0.25 * 4 * f1 * (1 - f1)
        seg3d("velours", P(ua + (ub - ua) * f0, w1 + 0.12, ZF + za), P(ua + (ub - ua) * f1, w1 + 0.12, ZF + zb), 0.02)
    obstacles.append(rect(u0, u1, w0, w1 + 0.15))


# ---------------------------------------------------------------- construction
for p in PIECES.values():
    ZF = ZF0 + p.niv
    if p.niv:  # pièce plus haute : son sol (et le seuil de ses portes) pour la marche du visiteur
        for r in moins((p.u0 - 0.5, p.u1 + 0.65, p.w0 - 0.5, p.w1 + 0.5), p.d.get("creux")):
            niveaux.append((rect(*r), ZF))
    sol(p)
    plafond(p)
    murs(p)
    for it in R["mobilier"].get(p.id, []):
        item(p, it)

# collisions : bandes de mur autour de chaque pièce, ouvertes aux portes et passages
for p in PIECES.values():
    for side in ("nord", "sud", "est", "ouest"):
        F = frame(p, side)
        a, b = p.long(side)
        v = voisin(p, side)
        t = v[1] if v else 1.0
        if side in ("nord", "sud"):
            a -= epaisseur(p, "ouest")
            b += epaisseur(p, "est")
        trous = sorted((o["position"] - o["largeur"] / 2, o["position"] + o["largeur"] / 2) for o in p.ouv[side] if o["type"] in ("porte", "passage"))
        s = a
        for lo, hi in trous + [(b, b)]:
            if lo > s:
                obstacles.append([F.uw(s, 0), F.uw(lo, 0), F.uw(lo, -t), F.uw(s, -t)])
            s = max(s, hi)

export(R.get("fichier", "rez_de_chaussee"))


# ---------------------------------------------------------------- données pour la visite (repère three.js : x, y = z Blender, z = -y Blender)
def poly3(p):
    return [t3(u, w) for u, w in rect(p.u0, p.u1, p.w0, p.w1)]


def article(nom):
    return nom[0].lower() + nom[1:]


sorties = []
for s in R.get("sorties", []):
    p = PIECES[s["piece"]]
    side = "nord" if s["vers"] == "le parc" else "sud"
    F = frame(p, side)
    u, w = F.uw(s["porte"], 0.7)
    du, dw = F.uw(s["porte"], 1.6)
    cu, cw = (p.u0 + p.u1) / 2, (p.w0 + p.w1) / 2
    sorties.append({"vers": s["vers"], "piece": p.id, "entree": article(p.d["nom"]),
                    "int": [hot(u, w, 0.8)], "ext": [hot(*s["ext"], s.get("rayon", 1.4))],
                    "dehors": vue(*s["dehors"]), "dedans": vue(du, dw, cu, cw)})

f = ROOT / "public/assets/data/interieurs.json"
if RDC and f.exists():  # l'ancienne salle de billard seule est remplacée par le rez-de-chaussée
    f.write_text(json.dumps([d for d in json.loads(f.read_text()) if d["id"] != "billard"], ensure_ascii=False, separators=(",", ":")))
# passages vers un autre niveau du logis (escaliers) : touche E, fondu, arrivée sur l'autre niveau
passages = [{"label": q["label"], "int": [hot(*q["centre"], q.get("rayon", 0.8))], "vers": q["vers"], "arrivee": vue(*q["arrivee"])}
            for q in R.get("passages", [])]
ecrire_interieur({
    "id": ID,
    "nom": R.get("nom", "Le rez-de-chaussée"),
    "sol": round(ZF0, 3),
    "niveaux": [{"poly": [t3(u, w) for u, w in pts], "y": round(z, 3)} for pts, z in niveaux],
    "plafond": round(max(p.ZC for p in PIECES.values()), 3),
    "obstacles": [[t3(u, w) for u, w in o] for o in obstacles],
    "lumieres": [{"x": round(q[0], 3), "y": round(q[2], 3), "z": round(-q[1], 3), "intensite": i, "portee": d, "piece": pc} for q, i, d, pc in lumieres],
    "ambiance": PIECES[R.get("piece_principale", "hall")].d["ambiance"],
    "pieces": [{"id": p.id, "nom": p.d["nom"], "poly": poly3(p), "ambiance": p.d["ambiance"]} for p in PIECES.values()],
    "arrivee": vue(*R["arrivees"][R.get("piece_principale", "hall")]),
    "arrivees": {k: vue(*v) for k, v in R["arrivees"].items()},
    "vues": {**{p.id: vue(*p.d["vue_photo"]) for p in PIECES.values()}, **{k: vue(*v) for k, v in R.get("vues", {}).items() if not k.startswith("_")}},
    "sorties": sorties,
    "passages": passages,
})
