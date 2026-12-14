"""Salle de billard (intérieur) : Blender headless → glTF + données pour la visite.

Usage : blender -b --factory-startup --python tools/blender/build_billard.py
Entrée : tools/salle_billard.json (à corriger à la main), tools/chateau.json (repère)
Sorties : public/assets/models/salle_billard.glb
          public/assets/data/interieurs.json  (sol, obstacles, lumières, entrées/sorties)
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from geo import *

R = json.loads((ROOT / "tools/salle_billard.json").read_text())
GROUPE[0] = "billard"
for k, v in R["couleurs"].items():
    if not k.startswith("_"):
        mat(k, v)
mat("parquet", R["couleurs"]["parquet"], 0.45)
mat("marbre", R["couleurs"]["marbre"], 0.3)
mat("laiton", R["couleurs"]["laiton"], 0.35, 0.6)
mat("abat_jour", R["couleurs"]["abat_jour"], 0.6, emit=0.8)
mat("ampoule", R["couleurs"]["ampoule"], 0.5, emit=3.0)
mat("jour", R["couleurs"]["jour"], 0.9, emit=1.2)
mat("abat_jour_clair", "#efe2c4", 0.7, emit=0.5)
mat("menuiserie", CH["materiaux"]["menuiserie"])

u0, u1, w0, w1 = R["piece"]
ZF = SOL + R["sol"]          # plancher (z Blender)
H = R["hauteur"]
ZC = ZF + H                  # plafond
EP = 0.4                     # épaisseur des murs (SUPPOSE)
obstacles = []               # emprises (u, w) pour les collisions


def mur(side):
    """Repère d'un mur vu de l'intérieur : s le long du mur, d vers l'intérieur de la pièce."""
    fuw = {"nord": lambda s, d: (s, w0 + d), "sud": lambda s, d: (s, w1 - d),
           "est": lambda s, d: (u1 - d, s), "ouest": lambda s, d: (u0 + d, s)}[side]

    class F:
        uw = staticmethod(fuw)

        @staticmethod
        def xyz(s, d, z):
            return P(*fuw(s, d), z)
    return F


LONG = {"nord": (u0, u1), "sud": (u0, u1), "est": (w0, w1), "ouest": (w0, w1)}


class Meuble:
    """Repère local d'un meuble : x le long, y vers l'avant (direction angle), z depuis le plancher."""

    def __init__(self, cu, cw, ang=0.0):
        a = math.radians(ang)
        self.c, self.f, self.l = (cu, cw), (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))

    def uw(self, x, y):
        return (self.c[0] + x * self.l[0] + y * self.f[0], self.c[1] + x * self.l[1] + y * self.f[1])

    def xyz(self, x, y, z):
        return P(*self.uw(x, y), ZF + z)

    def box(self, m, x0, x1, y0, y1, z0, z1):
        prism_uw(m, [self.uw(x0, y0), self.uw(x1, y0), self.uw(x1, y1), self.uw(x0, y1)], ZF + z0, ZF + z1)

    def lathe(self, m, x, y, z0, prof, n=12):
        lathe(m, *self.uw(x, y), ZF + z0, prof, n)

    def seg(self, m, a, b, r):
        seg3d(m, self.xyz(*a), self.xyz(*b), r)

    def obstacle(self, x0, x1, y0, y1):
        obstacles.append([self.uw(x0, y0), self.uw(x1, y0), self.uw(x1, y1), self.uw(x0, y1)])


# ---------------------------------------------------------------- enveloppe : plancher, plafond, murs, boiseries
box_uw("parquet", u0 - 0.05, u1 + 0.05, w0 - 0.05, w1 + 0.05, ZF - 0.15, ZF, group="sol_billard")
for k in range(1, int((w1 - w0) / 0.18)):  # lames de parquet (joints légers)
    w = w0 + k * 0.18
    box_uw("chemin", u0, u1, w - 0.004, w + 0.004, ZF, ZF + 0.002)
box_uw("plafond", u0 - 0.05, u1 + 0.05, w0 - 0.05, w1 + 0.05, ZC, ZC + 0.15)

# caissons du plafond : grille de poutres moulurées, angles coupés (octogones)
nu, nw = 5, 3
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
# corniche
for side in ("nord", "sud", "est", "ouest"):
    F = mur(side)
    a, b = LONG[side]
    fbox("plafond", F, a, b, 0, 0.22, H - 0.2 + ZF, ZC)
    fbox("plafond", F, a, b, 0, 0.3, H - 0.06 + ZF, ZC)

# ouvertures par mur : (centre, largeur, hauteur, type)
ouv = {"nord": [(f["u"], f["largeur"], f["hauteur"], "fenetre") for f in R["fenetres"]], "sud": [], "est": [], "ouest": []}
for p in R["portes"]:
    ouv[p["mur"]].append((p["position"], p["largeur"], p["hauteur"], "porte"))


def cadre(F, s0, s1, z0, z1, m="moulure", t=0.06, d=0.025):
    fbox(m, F, s0, s1, 0, d, z0, z0 + t)
    fbox(m, F, s0, s1, 0, d, z1 - t, z1)
    fbox(m, F, s0, s0 + t, 0, d, z0, z1)
    fbox(m, F, s1 - t, s1, 0, d, z0, z1)


def panneaux(F, a, b, z0, z1, larg=1.25):
    if b - a < 0.35:
        return
    n = max(1, round((b - a) / larg))
    for i in range(n):
        s0, s1 = a + (b - a) * i / n + 0.09, a + (b - a) * (i + 1) / n - 0.09
        cadre(F, s0, s1, ZF + z0, ZF + z1)


for side in ("nord", "sud", "est", "ouest"):
    F = mur(side)
    a, b = LONG[side]
    lst = sorted(ouv[side])
    # maçonnerie (derrière les boiseries), percée seulement pour les fenêtres
    s = a
    for c, w, h, typ in lst + [(b + 1e3, 0, 0, None)]:
        e = min(c - w / 2, b)
        if e > s:
            fbox("boiserie", F, s, e, -EP, 0, ZF, ZC)
        if typ is None:
            break
        if typ == "fenetre":
            fbox("boiserie", F, c - w / 2, c + w / 2, -EP, 0, ZF + h, ZC)
        else:
            fbox("boiserie", F, c - w / 2, c + w / 2, -EP, 0, ZF, ZC)
        s = c + w / 2
    # plinthe et cimaise
    fbox("moulure", F, a, b, 0, 0.03, ZF, ZF + 0.14)
    # panneaux moulurés entre les ouvertures
    s = a
    for c, w, h, typ in lst + [(b + 1e3, 0, 0, None)]:
        e = min(c - w / 2 - 0.12, b)
        if e > s:
            fbox("moulure", F, s, e, 0, 0.04, ZF + 0.9, ZF + 0.96)
            panneaux(F, s, e, 0.2, 0.84)
            panneaux(F, s, e, 1.05, H - 0.42)
        if typ is None:
            break
        s = c + w / 2 + 0.12
        # chambranle et panneau au-dessus
        fbox("moulure", F, c - w / 2 - 0.12, c - w / 2, 0, 0.05, ZF, ZF + h + 0.12)
        fbox("moulure", F, c + w / 2, c + w / 2 + 0.12, 0, 0.05, ZF, ZF + h + 0.12)
        fbox("moulure", F, c - w / 2 - 0.12, c + w / 2 + 0.12, 0, 0.05, ZF + h, ZF + h + 0.12)
        if H - h > 0.6:
            cadre(F, c - w / 2, c + w / 2, ZF + h + 0.22, ZC - 0.32)
        if typ == "fenetre":
            for s0, s1 in ((c - w / 2 - 0.02, c - w / 2), (c + w / 2, c + w / 2 + 0.02)):
                fbox("boiserie", F, s0, s1, -EP, 0, ZF, ZF + h)
            fbox("boiserie", F, c - w / 2, c + w / 2, -EP, 0, ZF + h, ZF + h + 0.02)
            fbox("jour", F, c - w / 2, c + w / 2, -0.34, -0.31, ZF, ZF + h)
            # menuiserie : cadre, meneau, petits-bois, soubassement
            for s0, s1 in ((c - w / 2, c - w / 2 + 0.07), (c + w / 2 - 0.07, c + w / 2), (c - 0.035, c + 0.035)):
                fbox("menuiserie", F, s0, s1, -0.31, -0.27, ZF, ZF + h)
            fbox("menuiserie", F, c - w / 2, c + w / 2, -0.31, -0.27, ZF, ZF + 0.5)
            for k in range(1, 6):
                z = ZF + 0.5 + (h - 0.5) * k / 6
                fbox("menuiserie", F, c - w / 2, c + w / 2, -0.31, -0.28, z - 0.02, z + 0.02)
            # rideaux à fleurs, plis et embrasses
            for sgn in (-1, 1):
                s0 = c + sgn * (w / 2 + 0.05)
                for k in range(6):
                    sa, sb = sorted((s0 - sgn * 0.08 * k + sgn * 0.33, s0 - sgn * 0.08 * (k + 1) + sgn * 0.33))
                    dk = 0.06 + 0.06 * (k % 2)
                    fbox("rideau", F, sa, sb + 0.01, 0.04, 0.04 + dk, ZF + 0.02, ZC - 0.25)
                fbox("rideau", F, s0 - 0.1 + sgn * 0.1, s0 + 0.12 + sgn * 0.1, 0.03, 0.2, ZF + 1.0, ZF + 1.08)
            seg3d("laiton", F.xyz(c - w / 2 - 0.55, 0.12, ZC - 0.22), F.xyz(c + w / 2 + 0.55, 0.12, ZC - 0.22), 0.02)
        else:
            fbox("moulure", F, c - w / 2, c + w / 2, -0.05, 0.02, ZF, ZF + h)  # vantaux
            fbox("cadre", F, c - 0.006, c + 0.006, 0, 0.025, ZF, ZF + h)
            for sgn in (-1, 1):
                sa, sb = sorted((c + sgn * 0.08, c + sgn * (w / 2 - 0.08)))
                cadre(F, sa, sb, ZF + 0.2, ZF + 1.0, m="boiserie", t=0.04, d=0.04)
                cadre(F, sa, sb, ZF + 1.15, ZF + h - 0.15, m="boiserie", t=0.04, d=0.04)
                fbox("laiton", F, c + sgn * 0.05 - 0.015, c + sgn * 0.05 + 0.015, 0, 0.07, ZF + 1.0, ZF + 1.18)

# ---------------------------------------------------------------- billard français (carambole)
bi = R["billard"]
cu, cw = bi["centre"]
L, W, HT = bi["longueur"], bi["largeur"], bi["hauteur"]
m = Meuble(cu, cw, 0)
m.box("palissandre", -W / 2, W / 2, -L / 2, L / 2, 0.55, 0.77)
m.box("palissandre", -W / 2 - 0.02, W / 2 + 0.02, -L / 2 - 0.02, L / 2 + 0.02, 0.5, 0.56)
for x0, x1, y0, y1 in ((-W / 2, W / 2, -L / 2, -L / 2 + 0.14), (-W / 2, W / 2, L / 2 - 0.14, L / 2),
                       (-W / 2, -W / 2 + 0.14, -L / 2, L / 2), (W / 2 - 0.14, W / 2, -L / 2, L / 2)):
    m.box("palissandre", x0, x1, y0, y1, 0.77, HT)
m.box("tapis_billard", -W / 2 + 0.14, W / 2 - 0.14, -L / 2 + 0.14, L / 2 - 0.14, 0.7, 0.79)
for x0, x1, y0, y1 in ((-W / 2 + 0.14, W / 2 - 0.14, -L / 2 + 0.14, -L / 2 + 0.19), (-W / 2 + 0.14, W / 2 - 0.14, L / 2 - 0.19, L / 2 - 0.14),
                       (-W / 2 + 0.14, -W / 2 + 0.19, -L / 2 + 0.14, L / 2 - 0.14), (W / 2 - 0.19, W / 2 - 0.14, -L / 2 + 0.14, L / 2 - 0.14)):
    m.box("tapis_billard", x0, x1, y0, y1, 0.79, HT - 0.01)
for k in range(1, 8):  # mouches (repères) en ivoire sur les bandes
    y = -L / 2 + L * k / 8
    for x in (-W / 2 + 0.07, W / 2 - 0.07):
        m.box("ivoire", x - 0.012, x + 0.012, y - 0.012, y + 0.012, HT, HT + 0.003)
for x in (-W / 2, W / 2):  # coins de laiton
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

# ---------------------------------------------------------------- lustres à abat-jour rouges, applique
lumieres = []


def lustre(cu, cw, hb, n):
    m = Meuble(cu, cw)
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
    lumieres.append((m.xyz(0, 0, hb + 0.2), 16, 11))


for lu in R["lustres"]:
    lustre(*lu["centre"], lu["hauteur_bas"], lu["bras"])

ap = R["applique"]
F = mur(ap["mur"])
for k in (-1, 0, 1):
    s = ap["position"] + k * 0.22
    seg3d("laiton", F.xyz(ap["position"], 0.02, ZF + ap["hauteur"] - 0.1), F.xyz(s, 0.2, ZF + ap["hauteur"]), 0.01)
    lathe("abat_jour", *F.uw(s, 0.2), ZF + ap["hauteur"], [(0.07, 0), (0.03, 0.09), (0, 0.1)], n=10)
lumieres.append((F.xyz(ap["position"], 0.4, ZF + ap["hauteur"]), 3, 5))

# ---------------------------------------------------------------- mobilier
pied = [(0.025, 0), (0.02, 0.05), (0.03, 0.1), (0.022, 0.18), (0.03, 0.24)]


def siege(m, Lx, D, assise, dossier, bras, tissu="tissu_fleuri", bois="acajou", accotoirs=True):
    for x in (-Lx / 2 + 0.06, Lx / 2 - 0.06):
        for y in (-D / 2 + 0.06, D / 2 - 0.06):
            m.lathe(bois, x, y, 0, [(r, z * assise / 0.3) for r, z in pied], n=8)
    m.box(bois, -Lx / 2, Lx / 2, -D / 2, D / 2, assise - 0.06, assise)
    m.box(tissu, -Lx / 2 + 0.04, Lx / 2 - 0.04, -D / 2 + 0.06, D / 2 - 0.02, assise, assise + 0.12)
    if dossier:
        m.box(tissu, -Lx / 2 + 0.04, Lx / 2 - 0.04, -D / 2, -D / 2 + 0.1, assise, dossier)
        m.box(bois, -Lx / 2, Lx / 2, -D / 2 - 0.01, -D / 2 + 0.11, dossier, dossier + 0.04)
    if accotoirs:
        for sgn in (-1, 1):
            x = sgn * (Lx / 2 - 0.05)
            m.box(tissu, x - 0.05, x + 0.05, -D / 2, D / 2 - 0.08, assise, bras)
            m.box(bois, x - 0.06, x + 0.06, -D / 2, D / 2 - 0.04, bras, bras + 0.04)
    m.obstacle(-Lx / 2 - 0.05, Lx / 2 + 0.05, -D / 2 - 0.05, D / 2 + 0.05)


for it in R["mobilier"]:
    t = it["type"]
    m = Meuble(*it["centre"], it.get("angle", 0))
    if t == "canape":
        siege(m, it["longueur"], 0.85, 0.42, 0.98, 0.68)
    elif t == "fauteuil":
        siege(m, 0.66, 0.62, 0.44, 1.02, 0.7)
    elif t in ("banquette", "banc"):
        Lx = it["longueur"]
        siege(m, Lx, 0.46, 0.44, 0.9 if t == "banc" else None, 0.66, tissu="velours", accotoirs=False)
        for x in (-Lx / 2 + 0.04, Lx / 2 - 0.04):
            for y in (-0.19, 0.19):
                m.lathe("acajou", x, y, 0.44, [(0.025, 0), (0.035, 0.08), (0.02, 0.16), (0.03, 0.2), (0.03, 0.24)], n=8)
    elif t == "gueridon":
        m.lathe("acajou", 0, 0, 0, [(0.3, 0), (0.3, 0.06), (0.12, 0.12), (0.09, 0.3), (0.07, 0.55), (0.12, 0.66), (0.0, 0.69)], n=14)
        m.lathe("marbre", 0, 0, 0.69, [(0.0001, 0), (0.56, 0), (0.56, 0.035), (0.0001, 0.035)], n=28)
        m.obstacle(-0.55, 0.55, -0.55, 0.55)
    elif t == "tapis_persan":
        a, b = it["taille"][0] / 2, it["taille"][1] / 2
        m.box("tapis_bord", -b, b, -a, a, 0, 0.01)
        m.box("tapis_persan", -b + 0.2, b - 0.2, -a + 0.2, a - 0.2, 0, 0.013)
        for y in (-a * 0.55, 0, a * 0.55):
            prism_uw("tapis_bord", [m.uw(0, y - 0.35), m.uw(0.3, y), m.uw(0, y + 0.35), m.uw(-0.3, y)], ZF, ZF + 0.016)
    elif t == "chemin":
        a, b = it["taille"][0] / 2, it["taille"][1] / 2
        m.box("chemin", -a, a, -b, b, 0, 0.01)  # posé le long de u (angle 0) : x = u
        n = 5
        for k in range(n):
            x = -a + (2 * a) * (k + 0.5) / n
            prism_uw("chemin_motif", [m.uw(x - 0.38, 0), m.uw(x, -b + 0.12), m.uw(x + 0.38, 0), m.uw(x, b - 0.12)], ZF, ZF + 0.014)
    elif t == "vitrine":
        Lx, D, Hv = it["longueur"], 0.45, 1.95
        m.box("acajou", -Lx / 2, Lx / 2, -D / 2, D / 2, 0, 0.3)
        m.box("vitrine_fond", -Lx / 2, Lx / 2, -D / 2, -D / 2 + 0.04, 0.3, Hv)
        for x in (-Lx / 2, Lx / 2 - 0.05, -0.025):
            m.box("acajou", x, x + 0.05, -D / 2, D / 2, 0.3, Hv)
        m.box("acajou", -Lx / 2 - 0.04, Lx / 2 + 0.04, -D / 2, D / 2 + 0.04, Hv, Hv + 0.1)
        for z in (0.75, 1.2, 1.6):
            m.box("acajou", -Lx / 2, Lx / 2, -D / 2, D / 2 - 0.03, z - 0.02, z)
            for k in range(5):
                x = -Lx / 2 + 0.15 + (Lx - 0.3) * k / 4
                if k % 2:
                    m.lathe("porcelaine", x, -0.05, z, [(0.05, 0), (0.06, 0.08), (0.04, 0.14), (0, 0.16)], n=8)
                else:
                    m.box("porcelaine", x - 0.1, x + 0.1, -D / 2 + 0.05, -D / 2 + 0.07, z, z + 0.2)
        m.obstacle(-Lx / 2 - 0.05, Lx / 2 + 0.05, -D / 2, D / 2 + 0.05)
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
        lumieres.append((m.xyz(0, 0, 1.0), 2.5, 4))
    elif t == "selle":
        m.box("acajou", -0.18, 0.18, -0.18, 0.18, 0.95, 0.99)
        m.box("acajou", -0.15, 0.15, -0.15, 0.15, 0.45, 0.48)
        for x in (-0.15, 0.13):
            for y in (-0.15, 0.13):
                m.box("acajou", x, x + 0.025, y, y + 0.025, 0, 0.99)
        m.lathe("porcelaine", 0, 0, 0.99, [(0.06, 0), (0.13, 0.06), (0.12, 0.14), (0.04, 0.17), (0.03, 0.2), (0, 0.21)], n=12)
        m.obstacle(-0.22, 0.22, -0.22, 0.22)

# cadres, gravures et trophée
for side, s, z, wd, ht in R["cadres"]:
    F = mur(side)
    fbox("cadre", F, s - wd / 2, s + wd / 2, 0.02, 0.05, ZF + z - ht / 2, ZF + z + ht / 2)
    fbox("gravure", F, s - wd / 2 + 0.07, s + wd / 2 - 0.07, 0.05, 0.055, ZF + z - ht / 2 + 0.07, ZF + z + ht / 2 - 0.07)
side, s, z = R["trophee"]
F = mur(side)
fbox("acajou", F, s - 0.14, s + 0.14, 0.02, 0.08, ZF + z - 0.18, ZF + z + 0.12)
for sgn in (-1, 1):
    pts = [(s + sgn * (0.1 + 0.06 * k), ZF + z + 0.012 * k * k - 0.01 * k, 0.1 + 0.015 * k) for k in range(7)]
    for (a1, z1, d1), (a2, z2, d2) in zip(pts, pts[1:]):
        seg3d("ivoire", F.xyz(a1, d1, z1), F.xyz(a2, d2, z2), 0.022 - 0.002 * abs(a1 - s) / 0.06)

# murs pour les collisions (bandes à l'extérieur de la pièce)
for r in ((u0 - 1, u1 + 1, w0 - 1, w0), (u0 - 1, u1 + 1, w1, w1 + 1), (u0 - 1, u0, w0, w1), (u1, u1 + 1, w0, w1)):
    obstacles.append(rect(*r))

export("salle_billard")


# ---------------------------------------------------------------- données pour la visite (repère three.js : x, y = z Blender, z = -y Blender)
def t3(u, w):
    x, y, _ = P(u, w, 0)
    return [round(x, 3), round(-y, 3)]


def vue(u, w, tu, tw):
    (x, z), (tx, tz) = t3(u, w), t3(tu, tw)
    return {"x": x, "z": z, "yaw": round(math.atan2(-(tx - x), -(tz - z)), 4)}


def hot(u, w, r):
    x, z = t3(u, w)
    return {"x": x, "z": z, "r": r}


data = [{
    "id": "billard",
    "nom": "La salle de billard",
    "sol": round(ZF, 3),
    "plafond": round(ZC, 3),
    "obstacles": [[t3(u, w) for u, w in o] for o in obstacles],
    "lumieres": [{"x": round(p[0], 3), "y": round(p[2], 3), "z": round(-p[1], 3), "intensite": i, "portee": d} for p, i, d in lumieres],
    "arrivee": vue(27.5, -15.7, 36.9, -14.0),
    "sorties": [
        {"vers": "le parc", "int": [hot(f["u"], w0 + 0.7, 1.1) for f in R["fenetres"]],
         "ext": [hot(f["u"], w0 - 1.6, 1.8) for f in R["fenetres"]],
         "dehors": vue(29.5, -19.6, 22.0, -26.0), "dedans": vue(29.5, w0 + 0.9, 33.1, -14.2)},
        {"vers": "la cour", "int": [hot(30.4, w1 - 0.6, 1.0)], "ext": [hot(28.0, -3.4, 1.6)],
         "dehors": vue(28.0, -2.7, 15.0, 20.0), "dedans": vue(30.4, w1 - 0.8, 33.1, -14.6)},
    ],
}]
(ROOT / "public/assets/data/interieurs.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
print("→ public/assets/data/interieurs.json")
