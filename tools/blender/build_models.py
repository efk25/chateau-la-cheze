"""Génère le modèle 3D du château (et des volumes neutres de la ferme) dans Blender, puis l'exporte en glTF.

Usage : blender -b --factory-startup --python tools/blender/build_models.py
Entrées : tools/chateau.json          (description du château : à corriger à la main)
          data/processed/scene.json   (bases des murs, sol, ferme : tools/analyze_buildings.py)
Sorties : public/assets/models/batiments.glb  (+ data/processed/batiments.blend pour inspection)

Repère Blender : x = est, y = nord, z = altitude - origin_alt (l'export glTF convertit en Y-haut).
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from geo import *

for k, v in CH["materiaux"].items():
    if not k.startswith("_"):
        mat(k, v)
mat("vitre", CH["materiaux"]["vitre"], 0.25)
mat("fer", CH["materiaux"]["fer"], 0.5, 0.3)
mat("lanterne", "#efe2bf", 0.4)
mat("ferme_mur", "#d8d2c6")
mat("ferme_toit", "#8e8a86")

# ---------------------------------------------------------------- repère de façade : (s le long, d vers l'extérieur, z)
def facade(part, side, s=None, avant_corps=True):
    u0, u1, w0, w1 = part["murs"]
    ac = part.get("avant_corps")
    if avant_corps and side == "sud" and ac and s is not None and ac[0] - 0.01 <= s <= ac[1] + 0.01:
        w1 = ac[3]
    fuw = {"nord": lambda s, d: (s, w0 - d), "sud": lambda s, d: (s, w1 + d),
           "est": lambda s, d: (u1 + d, s), "ouest": lambda s, d: (u0 - d, s)}[side]

    class F:
        uw = staticmethod(fuw)

        @staticmethod
        def xyz(s, d, z):
            return P(*fuw(s, d), z)
    return F


# ---------------------------------------------------------------- menuiseries
def croisillons(F, c, z0, w, h, dd, rows, mullion=True, b=0.07):
    m = "menuiserie"
    fbox(m, F, c - w / 2, c - w / 2 + b, dd, dd + 0.04, z0, z0 + h)
    fbox(m, F, c + w / 2 - b, c + w / 2, dd, dd + 0.04, z0, z0 + h)
    fbox(m, F, c - w / 2, c + w / 2, dd, dd + 0.04, z0, z0 + b)
    fbox(m, F, c - w / 2, c + w / 2, dd, dd + 0.04, z0 + h - b, z0 + h)
    if mullion:
        fbox(m, F, c - 0.035, c + 0.035, dd, dd + 0.045, z0, z0 + h)
    for k in range(1, rows):
        zz = z0 + h * k / rows
        fbox(m, F, c - w / 2, c + w / 2, dd, dd + 0.03, zz - 0.02, zz + 0.02)


def encadrement(F, c, z0, w, h, dd=0.0, t=0.16, appui=True, mat="pierre_claire"):
    fbox(mat, F, c - w / 2 - t, c - w / 2, dd, dd + 0.08, z0 - (0.06 if appui else 0), z0 + h + t)
    fbox(mat, F, c + w / 2, c + w / 2 + t, dd, dd + 0.08, z0 - (0.06 if appui else 0), z0 + h + t)
    fbox(mat, F, c - w / 2, c + w / 2, dd, dd + 0.08, z0 + h, z0 + h + t)
    if appui:
        fbox(mat, F, c - w / 2 - t - 0.05, c + w / 2 + t + 0.05, dd, dd + 0.13, z0 - 0.13, z0)


def fenetre(F, c, z0, w, h, dd=0.0, kind="fenetre", t=0.16):
    if kind == "lucarne":  # fenêtre de lucarne : vitrage et petits-bois seulement
        fbox("vitre", F, c - w / 2, c + w / 2, dd - 0.06, dd + 0.005, z0, z0 + h)
        croisillons(F, c, z0, w, h, dd, max(2, round(h / 0.45)))
        return
    encadrement(F, c, z0, w, h, dd, t, appui=(kind == "fenetre"))
    fbox("vitre", F, c - w / 2, c + w / 2, dd - 0.06, dd + 0.005, z0, z0 + h)
    zg = z0
    if kind == "porte_fenetre":  # soubassement plein en bas
        fbox("menuiserie", F, c - w / 2, c + w / 2, dd - 0.06, dd + 0.03, z0, z0 + 0.5)
        zg = z0 + 0.5
    croisillons(F, c, zg, w, z0 + h - zg, dd, max(2, round((z0 + h - zg) / 0.5)))


def porte(F, c, z0, w, h, dd=0.0):
    encadrement(F, c, z0, w, h, dd, appui=False)
    hp = h * 0.72
    fbox("porte", F, c - w / 2, c + w / 2, dd - 0.06, dd + 0.02, z0, z0 + hp)
    fbox("vitre", F, c - 0.012, c + 0.012, dd, dd + 0.025, z0, z0 + hp)
    for sgn in (-1, 1):  # panneaux en relief
        s0, s1 = sorted((c + sgn * 0.08, c + sgn * (w / 2 - 0.08)))
        fbox("porte", F, s0, s1, dd, dd + 0.045, z0 + 0.15, z0 + hp * 0.42)
        fbox("porte", F, s0, s1, dd, dd + 0.045, z0 + hp * 0.5, z0 + hp - 0.12)
    fbox("vitre", F, c - w / 2, c + w / 2, dd - 0.06, dd + 0.005, z0 + hp, z0 + h)  # imposte
    croisillons(F, c, z0 + hp, w, h - hp, dd, 1)


def porte_cochere(F, c, z0, w, h, dd=0.0):
    r = w / 2
    zs = z0 + h - r
    t = 0.3
    fbox("pierre_claire", F, c - r - t, c - r, dd, dd + 0.1, z0, zs)
    fbox("pierre_claire", F, c + r, c + r + t, dd, dd + 0.1, z0, zs)
    ring("pierre_claire", F, c, zs, r, r, t, dd, dd + 0.1, 0, math.pi, 12)
    fbox("pierre_claire", F, c - 0.2, c + 0.2, dd, dd + 0.13, zs + r - 0.05, zs + r + t + 0.04)  # clé
    poly = [(c - r, z0), (c + r, z0)] + ellipse(c, zs, r, r, 0, math.pi, 12)[0:]
    extrude("porte", F, poly, dd - 0.15, dd + 0.0)
    for k in range(1, 8):  # planches
        s = c - r + 2 * r * k / 8
        top = zs + math.sqrt(max(r * r - (s - c) ** 2, 0)) - 0.03
        fbox("fer" if k == 4 else "porte", F, s - 0.015, s + 0.015, dd, dd + 0.02, z0, top)


def oculus(F, c, zc, rx, rz, dd=0.0):
    ring("pierre_claire", F, c, zc, rx, rz, 0.14, dd, dd + 0.08)
    extrude("vitre", F, ellipse(c, zc, rx, rz), dd - 0.06, dd + 0.005)
    fbox("menuiserie", F, c - rx, c + rx, dd, dd + 0.03, zc - 0.025, zc + 0.025)
    fbox("menuiserie", F, c - 0.025, c + 0.025, dd, dd + 0.03, zc - rz, zc + rz)


def lanterne(F, c, z0, w, h):
    fbox("fer", F, c - 0.025, c + 0.025, 0, 0.42, z0 + h + 0.05, z0 + h + 0.1)
    dc = 0.42
    fbox("lanterne", F, c - w / 2 + 0.03, c + w / 2 - 0.03, dc - w / 2 + 0.03, dc + w / 2 - 0.03, z0 + 0.05, z0 + h - 0.05)
    fbox("fer", F, c - w / 2, c + w / 2, dc - w / 2, dc + w / 2, z0, z0 + 0.05)
    fbox("fer", F, c - w / 2 - 0.02, c + w / 2 + 0.02, dc - w / 2 - 0.02, dc + w / 2 + 0.02, z0 + h - 0.05, z0 + h + 0.02)
    extrude("fer", F, [(c - w / 4, z0 + h + 0.02), (c + w / 4, z0 + h + 0.02), (c, z0 + h + 0.15)], dc - w / 4, dc + w / 4)


def treillage(F, c, z0, w, h):
    pas = 0.28
    n = max(1, int(w / pas))
    for k in range(n + 1):
        s = c - w / 2 + w * k / n
        fbox("treillage", F, s - 0.018, s + 0.018, 0, 0.04, z0, z0 + h)
    m = max(1, int(h / pas))
    for k in range(m + 1):
        z = z0 + h * k / m
        fbox("treillage", F, c - w / 2, c + w / 2, 0.04, 0.07, z - 0.018, z + 0.018)


def niveau(part, F, pos, bas):
    """z Blender du bas d'une ouverture."""
    rdc = part.get("rdc", 0)
    if rdc == "terrain":
        return ground(*F.uw(pos, 0.8)) + bas
    return SOL + rdc + bas


def ouverture(part, op):
    typ, side, pos, bas, w, h = op
    F = facade(part, side, pos)
    z0 = niveau(part, F, pos, bas)
    if typ in ("fenetre", "porte_fenetre"):
        fenetre(F, pos, z0, w, h, kind=typ)
    elif typ == "porte":
        porte(F, pos, z0, w, h)
    elif typ == "porte_cochere":
        porte_cochere(F, pos, z0, w, h)
    elif typ in ("oculus", "oeil_ovale"):
        oculus(F, pos, z0 + h / 2, w / 2, h / 2)
    elif typ == "lanterne":
        lanterne(F, pos, z0, w, h)
    elif typ == "treillage":
        treillage(F, pos, z0, w, h)
    else:
        raise ValueError("ouverture inconnue : " + typ)


# ---------------------------------------------------------------- toits
def ring_roof(mat, rings, murs):
    """Toit par anneaux : rectangles [u0, u1, w0, w1, z] de l'égout au faîtage (le dernier peut être une ligne).
    La sous-face n'est qu'un anneau d'avant-toit autour des murs : l'intérieur reste ouvert (pièces visitables).
    Le toit n'est pas un volume fermé : ses faces sont orientées ici et exclues du recalcul des normales."""
    bm = B(mat)
    loops = [[bm.verts.new(P(u, w, SOL + r[4])) for u, w in rect(*r[:4])] for r in rings]
    z0 = SOL + rings[0][4]
    inner = [bm.verts.new(P(u, w, z0)) for u, w in rect(*murs)]
    new = [v for lp in loops for v in lp] + inner
    faces = []
    for i in range(4):  # anneau de sous-face
        j = (i + 1) % 4
        faces.append(("bas", face(bm, (loops[0][i], loops[0][j], inner[j], inner[i]))))
    for a, b in zip(loops, loops[1:]):
        for i in range(4):
            j = (i + 1) % 4
            if (b[i].co - b[j].co).length < 1e-3:
                faces.append(("haut", face(bm, (a[i], a[j], b[i]))))
            else:
                faces.append(("haut", face(bm, (a[i], a[j], b[j], b[i]))))
    top = loops[-1]
    if (top[0].co - top[1].co).length > 1e-3 and (top[1].co - top[2].co).length > 1e-3:
        faces.append(("haut", face(bm, top)))
    bmesh.ops.remove_doubles(bm, verts=new, dist=1e-3)
    cu, cw = (rings[0][0] + rings[0][1]) / 2, (rings[0][2] + rings[0][3]) / 2
    centre = Vector(P(cu, cw, z0 - 6))
    for kind, f in faces:
        if f is None or not f.is_valid:
            continue
        f.normal_update()
        want = Vector((0, 0, -1)) if kind == "bas" else (f.calc_center_median() - centre)
        if f.normal.dot(want) < 0:
            f.normal_flip()
        f.tag = True


def profil_toit(part, side):
    """[(x, z)] : x = distance vers l'intérieur depuis le nu du mur, z = hauteur du toit (au-dessus du sol de la cour)."""
    u0, u1, w0, w1 = part["murs"]
    pts = []
    for r in part["anneaux"]:
        x = {"nord": r[2] - w0, "sud": w1 - r[3], "est": u1 - r[1], "ouest": r[0] - u0}[side]
        pts.append((x, r[4]))
    return pts


def z_toit(prof, x):
    for (x0, z0), (x1, z1) in zip(prof, prof[1:]):
        if x <= x1 or (x1, z1) == prof[-1]:
            return z0 + (z1 - z0) * (x - x0) / (x1 - x0) if x1 > x0 else z1
    return prof[-1][1]


def x_toit(prof, z):
    for (x0, z0), (x1, z1) in zip(prof, prof[1:]):
        if z <= z1:
            return x0 + (x1 - x0) * (z - z0) / (z1 - z0) if z1 > z0 else x1
    return prof[-1][0]


def lucarne(part, luc):
    style, side, pos, ww, wh = luc
    F = facade(part, side, pos, avant_corps=False)
    prof = profil_toit(part, side)
    (x0, z0), (x1, z1) = prof[0], prof[1]
    raide = (z1 - z0) / max(x1 - x0, 1e-3) > 1.5  # brisis de toit à la Mansart : lucarne presque au nu du mur
    xf = 0.1 if raide else 0.35
    zw0 = z_toit(prof, xf) + 0.15
    fr = part.get("fronton")
    if fr and side == "sud" and fr["u0"] < pos < fr["u1"]:  # derrière le fronton : la lucarne monte au-dessus
        zw0 = SOL + fr["sommet"] + 0.15
        xf = x_toit(prof, zw0 - SOL - 0.15)
    else:
        zw0 += SOL
    zf = SOL + z_toit(prof, xf)
    zw1 = zw0 + wh
    a = ww / 2 + 0.2
    if style == "fronton":
        top = [(-a - 0.08, zw1 + 0.18), (0, zw1 + 0.18 + (a + 0.08) * 0.45), (a + 0.08, zw1 + 0.18)]
    elif style == "cintree":
        top = [(-a + 2 * a * i / 10, zw1 + 0.12 + 0.35 * a * (1 - ((-a + 2 * a * i / 10) / a) ** 2)) for i in range(11)]
    elif style in ("capucine", "colombier"):
        top = [(-a - 0.08, zw1 + 0.12), (0, zw1 + 0.12 + (a + 0.08) * 0.95), (a + 0.08, zw1 + 0.12)]
    elif style == "oeil":
        top = [(x, zw0 + wh / 2 + math.sqrt(max(a * a - x * x, 0))) for x in [-a + 2 * a * i / 12 for i in range(13)]]
    else:
        raise ValueError("lucarne inconnue : " + style)
    poly = [(pos + top[0][0], zf - 0.5), (pos + top[-1][0], zf - 0.5)] + [(pos + s, z) for s, z in top[::-1]]
    ztop = max(z for _, z in top)
    xb = min(x_toit(prof, ztop - SOL) + 0.4, prof[-1][0])
    if part.get("interieur_visitable"):  # ne pas faire dépasser la lucarne sous la charpente intérieure
        xb = min(xb, xf + 0.7)
    face_mat = {"fronton": "pierre_claire", "cintree": "menuiserie", "capucine": "menuiserie"}.get(style, part.get("mur", "mur"))
    couv = part["couverture"]
    extrude(face_mat, F, poly, -xf - 0.18, -xf)
    extrude(couv, F, poly, -xb, -xf - 0.18)
    roof_edge(couv, F, [(pos + s, z) for s, z in top], 0.09, -xb, -xf + 0.06)
    dd = -xf
    if style == "colombier":  # trou d'envol des pigeons
        zc = zw0 + wh * 0.5
        extrude("vitre", F, ellipse(pos, zc, 0.17, 0.17, n=14), dd - 0.1, dd + 0.02)
        fbox("pierre_claire", F, pos - 0.3, pos + 0.3, dd, dd + 0.22, zc - 0.26, zc - 0.2)
    elif style == "oeil":
        oculus(F, pos, zw0 + wh / 2, ww / 2, ww / 2, dd)
    else:
        fenetre(F, pos, zw0, ww, wh, dd, kind="lucarne")


def dalle(mat, group, u0, u1, w0, w1, dz=0.05, pas=1.0):
    """Dalle mince qui suit le sol (pavage, pelouses)."""
    bm = B(mat, group)
    nu, nw = max(1, math.ceil((u1 - u0) / pas)), max(1, math.ceil((w1 - w0) / pas))
    us = [u0 + (u1 - u0) * i / nu for i in range(nu + 1)]
    ws = [w0 + (w1 - w0) * j / nw for j in range(nw + 1)]
    top = [[bm.verts.new(P(u, w, ground(u, w) + dz)) for u in us] for w in ws]
    for j in range(nw):
        for i in range(nu):
            face(bm, (top[j][i], top[j][i + 1], top[j + 1][i + 1], top[j + 1][i]))
    contour = [top[0][i] for i in range(nu)] + [top[j][nu] for j in range(nw)] + \
              [top[nw][i] for i in range(nu, 0, -1)] + [top[j][0] for j in range(nw, 0, -1)]
    bas = [bm.verts.new(v.co - Vector((0, 0, 0.3))) for v in contour]
    k = len(contour)
    for i in range(k):
        face(bm, (contour[i], contour[(i + 1) % k], bas[(i + 1) % k], bas[i]))
    face(bm, bas)


# ---------------------------------------------------------------- château
def murs_part(wm, p, base, top):
    """Prisme des murs d'une partie, sans les pans collés à une partie voisine (invisibles du dehors) :
    jusqu'à la hauteur de la voisine seulement, pour ne pas traverser les pièces visitables."""
    pts = rect(*p["murs"])
    bm = B(wm)
    lo = [bm.verts.new(P(u, w, base)) for u, w in pts]
    hi = [bm.verts.new(P(u, w, top)) for u, w in pts]
    face(bm, hi)
    for i in range(4):
        j = (i + 1) % 4
        (ua, wa), (ub, wb) = pts[i], pts[j]
        hc = None
        for q in CH["parties"]:
            if q is p or "hauteur_murs" not in q or q.get("toit") == "appentis":
                continue
            qu0, qu1, qw0, qw1 = q["murs"]
            if abs(ua - ub) < 1e-6:   # côté à u constant
                ok = (abs(qu1 - ua) < 0.05 or abs(qu0 - ua) < 0.05) and qw0 <= min(wa, wb) + 0.05 and qw1 >= max(wa, wb) - 0.05
            else:                     # côté à w constant
                ok = (abs(qw1 - wa) < 0.05 or abs(qw0 - wa) < 0.05) and qu0 <= min(ua, ub) + 0.05 and qu1 >= max(ua, ub) - 0.05
            if ok:
                hc = max(hc or base, SOL + q["hauteur_murs"])
        if hc is None:
            face(bm, (lo[i], lo[j], hi[j], hi[i]))
        elif hc < top - 0.01:
            m0, m1 = bm.verts.new(P(ua, wa, hc)), bm.verts.new(P(ub, wb, hc))
            face(bm, (m0, m1, hi[j], hi[i]))


for p in CH["parties"]:
    base = S["bases"][p["id"]]
    wm = p.get("mur", "mur")
    u0, u1, w0, w1 = p["murs"]
    if p["toit"] == "appentis":
        tops = [SOL + h for h in (p["h_u0"], p["h_u1"], p["h_u1"], p["h_u0"])]
        prism_uw(wm, rect(u0, u1, w0, w1), base, 0, tops=tops)
        e = 0.25
        k = (p["h_u1"] - p["h_u0"]) / (u1 - u0)
        hz = lambda u: SOL + p["h_u0"] + k * (u - u0)
        r = rect(u0 - e, u1 + e, w0, w1 + e)
        bm = B(p["couverture"])
        solid(bm, [[bm.verts.new(P(u, w, hz(u) + dz)) for u, w in r] for dz in (0.02, 0.16)])
        continue
    murs_part(wm, p, base, SOL + p["hauteur_murs"])
    if "avant_corps" in p:
        a = p["avant_corps"]
        prism_uw(wm, rect(*a), base, SOL + p["hauteur_murs"])
    if isinstance(p.get("rdc"), (int, float)):  # soubassement
        top = SOL + p["rdc"] + 0.45
        for r in [p["murs"]] + ([p["avant_corps"]] if "avant_corps" in p else []):
            a0, a1, b0, b1 = r
            for q in ((a0 - 0.04, a1 + 0.04, b0 - 0.04, b0 + 0.3), (a0 - 0.04, a1 + 0.04, b1 - 0.3, b1 + 0.04),
                      (a0 - 0.04, a0 + 0.3, b0, b1), (a1 - 0.3, a1 + 0.04, b0, b1)):  # anneau : l'intérieur reste libre
                box_uw("soubassement", *q, base, top)
    if p["toit"] == "anneaux":
        ring_roof(p["couverture"], p["anneaux"], p["murs"])
    elif p["toit"] == "plat":
        prism_uw(p["couverture"], rect(u0, u1, w0, w1, e=0.08), SOL + p["hauteur_murs"], SOL + p["hauteur_murs"] + 0.35)
    rects = [p["murs"]] + ([p["avant_corps"]] if "avant_corps" in p else [])
    for hb, ep, sail in p.get("bandeaux", []):
        for a0, a1, b0, b1 in rects:  # anneau : l'intérieur reste libre (plancher de l'étage visitable)
            e = sail
            for q in ((a0 - e, a1 + e, b0 - e, b0 + 0.3), (a0 - e, a1 + e, b1 - 0.3, b1 + e),
                      (a0 - e, a0 + 0.3, b0, b1), (a1 - 0.3, a1 + e, b0, b1)):
                box_uw("pierre_claire", *q, SOL + hb, SOL + hb + ep)
    if p.get("chaines_angle"):
        zt = SOL + p["hauteur_murs"] - 0.3
        for r in rects:
            for i in (0, 1):
                for j in (0, 1):
                    uc, wc, su, sw = r[i], r[2 + j], (1 if i else -1), (1 if j else -1)
                    z, k = base, 0
                    while z < zt - 0.1:
                        z1 = min(z + 0.5, zt)
                        lu, lw = (0.65, 0.35) if k % 2 == 0 else (0.35, 0.65)
                        box_uw("pierre_claire", uc - su * lu, uc + su * 0.03, wc - sw * lw, wc + sw * 0.03, z, z1 - 0.025)
                        z, k = z1, k + 1
    for op in p.get("ouvertures", []):
        ouverture(p, op)
    for luc in p.get("lucarnes", []):
        lucarne(p, luc)

    # fronton de l'avant-corps
    fr = p.get("fronton")
    if fr:
        c = (fr["u0"] + fr["u1"]) / 2
        F = facade(p, "sud", c)
        zb, zs = SOL + fr["base"], SOL + fr["sommet"]
        tri = [(fr["u0"] - 0.1, zb), (fr["u1"] + 0.1, zb), (c, zs)]
        prof = profil_toit(p, "sud")
        back = -(x_toit(prof, fr["sommet"]) + 0.6 + 0.6)
        extrude("pierre_claire", F, tri, -0.3, 0.0)
        extrude(p["couverture"], F, tri, back, -0.3)
        roof_edge("pierre_claire", F, [tri[0], tri[2], tri[1]], 0.22, -0.3, 0.3)
        roof_edge(p["couverture"], F, [(tri[0][0] - 0.1, zb + 0.15), (c, zs + 0.2), (tri[1][0] + 0.1, zb + 0.15)], 0.08, back, -0.3)
        oculus(F, c, zb + (zs - zb) * 0.42, 0.42, 0.3, 0.0)

    # perron sur le parc
    pr = p.get("perron")
    if pr:
        F = facade(p, pr["facade"], pr["position"])
        c, L, D = pr["position"], pr["largeur"], pr["profondeur"]
        zt = SOL + p["rdc"] + 0.15
        zg = ground(*F.uw(c, D + 1.0))
        fbox("pierre_claire", F, c - L / 2, c + L / 2, 0, D, zg - 0.3, zt)
        n = max(1, round((zt - zg) / 0.17))
        rise, run, lm = (zt - zg) / n, 0.3, pr.get("largeur_marches", 1.3)
        esc = pr.get("escalier", "vers_ouest")
        if esc == "face":  # marches perpendiculaires à la façade
            for k in range(1, n + 1):
                fbox("pierre_claire", F, c - L / 2, c + L / 2, D + (k - 1) * run, D + k * run, zg - 0.3, zt - k * rise)
        elif esc == "double":  # double escalier : une volée de chaque côté du palier, qui s'évase en descendant
            for sg in (-1, 1):
                se = c + sg * L / 2
                for k in range(1, n + 1):
                    s0, s1 = sorted((se + sg * (k - 1) * run, se + sg * k * run))
                    fbox("pierre_claire", F, s0, s1, 0, lm + 0.06 * k, zg - 0.3, zt - k * rise)
                    fbox("soubassement", F, s0, s1, lm + 0.06 * k, lm + 0.06 * k + 0.02, zt - k * rise - 0.03, zt - k * rise - 0.02)
                # mur d'échiffre courbe sous la rampe (maçonnerie de la volée)
                for k in range(n):
                    s0, s1 = sorted((se + sg * k * run, se + sg * (k + 1) * run))
                    dk = lm + 0.06 * (k + 1)
                    fbox("soubassement", F, s0, s1, dk, dk + 0.25, zg - 0.3, zt - (k + 1) * rise + 0.25)
            fbox("soubassement", F, c - L / 2, c + L / 2, D, D + 0.25, zg - 0.3, zt + 0.02)  # mur de face du palier
        else:
            sgn = 1 if esc == "vers_est" else -1
            if F.uw(1, 0)[0] < F.uw(0, 0)[0]:  # s croît vers l'ouest sur cette façade
                sgn = -sgn
            se = c + sgn * L / 2
            for k in range(1, n + 1):
                s0, s1 = sorted((se + sgn * (k - 1) * run, se + sgn * k * run))
                fbox("pierre_claire", F, s0, s1, 0, lm, zg - 0.3, zt - k * rise)
        if pr.get("garde_corps", True) and esc == "double":
            # garde-corps en fer forgé à rinceaux : volée gauche, front du palier, volée droite
            H = 0.95
            rails = []
            for sg in (-1, 1):
                se = c + sg * L / 2
                rails.append([(se + sg * n * run, lm + 0.06 * n + 0.12, zt - n * rise), (se, lm + 0.12, zt), (se, D + 0.12, zt)])
            rail = rails[0] + [(c + L / 2, D + 0.12, zt)] + rails[1][::-1]
            for (s0, d0, z0), (s1, d1, z1) in zip(rail, rail[1:]):
                seg3d("fer", F.xyz(s0, d0, z0 + H), F.xyz(s1, d1, z1 + H), 0.025)
                seg3d("fer", F.xyz(s0, d0, z0 + 0.12), F.xyz(s1, d1, z1 + 0.12), 0.015)
                ln = math.hypot(s1 - s0, d1 - d0)
                for i in range(int(ln / 0.3) + 1):
                    t = i * 0.3 / max(ln, 1e-6)
                    s, d, z = s0 + (s1 - s0) * t, d0 + (d1 - d0) * t, z0 + (z1 - z0) * t
                    seg3d("fer", F.xyz(s, d, z + 0.12), F.xyz(s, d, z + H), 0.012)
                    if t + 0.15 / max(ln, 1e-6) <= 1:  # rinceaux : deux volutes entre chaque barreau
                        t2 = t + 0.15 / max(ln, 1e-6)
                        sm, dm, zm = s0 + (s1 - s0) * t2, d0 + (d1 - d0) * t2, z0 + (z1 - z0) * t2
                        for zc in (zm + 0.36, zm + 0.7):
                            pts = [(sm + (s1 - s0) / max(ln, 1e-6) * 0.11 * math.cos(2 * math.pi * j / 8), dm + (d1 - d0) / max(ln, 1e-6) * 0.11 * math.cos(2 * math.pi * j / 8),
                                    zc + 0.13 * math.sin(2 * math.pi * j / 8)) for j in range(9)]
                            for a_, b_ in zip(pts, pts[1:]):
                                seg3d("fer", F.xyz(*a_), F.xyz(*b_), 0.008)
            for s, d, z in (rail[0], rail[-1]):
                lathe("fer", *F.uw(s, d), z, [(0.07, 0), (0.06, H), (0.1, H + 0.05), (0, H + 0.25)], n=8)
        elif pr.get("garde_corps", True) and esc != "face":
            # garde-corps en fer forgé : palier puis rampe le long des marches
            H = 0.95
            rail = [(c - sgn * L / 2, 0.06, zt), (c - sgn * L / 2, D - 0.05, zt), (se, D - 0.05, zt), (se, lm - 0.05, zt),
                    (se + sgn * n * run, lm - 0.05, zt - n * rise)]
            for (s0, d0, z0), (s1, d1, z1) in zip(rail, rail[1:]):
                seg3d("fer", F.xyz(s0, d0, z0 + H), F.xyz(s1, d1, z1 + H), 0.025)
                seg3d("fer", F.xyz(s0, d0, z0 + 0.12), F.xyz(s1, d1, z1 + 0.12), 0.015)
                ln = math.hypot(s1 - s0, d1 - d0)
                for i in range(int(ln / 0.14) + 1):
                    t = i * 0.14 / max(ln, 1e-6)
                    s, d, z = s0 + (s1 - s0) * t, d0 + (d1 - d0) * t, z0 + (z1 - z0) * t
                    seg3d("fer", F.xyz(s, d, z), F.xyz(s, d, z + H), 0.01)
            s, d, z = rail[-1]
            lathe("fer", *F.uw(s, d), z, [(0.05, 0), (0.05, H), (0.09, H + 0.05), (0, H + 0.2)], n=8)

    # épis de faîtage
    for u, w, h in p.get("epis", []):
        z = SOL + max(r[4] for r in p["anneaux"])
        lathe("zinc", u, w, z - 0.1, [(0.14, 0), (0.06, 0.3), (0.05, 0.4), (0.1, 0.5), (0.08, 0.62), (0.02, 0.7), (0.02, h), (0, h + 0.08)], n=10)
        x, y, _ = P(u, w, 0)
        seg3d("fer", (x - 0.25, y, z + h * 0.8), (x + 0.25, y, z + h * 0.8), 0.012)
        seg3d("fer", (x, y - 0.25, z + h * 0.8), (x, y + 0.25, z + h * 0.8), 0.012)

    # treille et pavage le long des ailes
    t = p.get("treille")
    if t:
        F = facade(p, t["facade"])
        s, k = t["de"], 0
        while s < t["a"]:
            s1 = min(s + 1.6, t["a"])
            j = (k * 37 % 11) / 11
            fbox("treille", F, s, s1, 0.04, 0.28 + 0.1 * j, SOL + 2.3 + 0.1 * j, SOL + 2.85 + 0.08 * ((k * 53 % 7) / 7))
            s, k = s1, k + 1
        s = t["de"] + 0.6
        while s < t["a"]:
            zg = ground(*F.uw(s, 0.3))
            seg3d("cep", F.xyz(s, 0.12, zg - 0.1), F.xyz(s + 0.15, 0.12, SOL + 2.4), 0.05)
            s += 3.5
    pv = p.get("pavage")
    if pv:
        F = facade(p, pv["facade"])
        (ua, wa), (ub, wb) = F.uw(pv["de"], 0), F.uw(pv["a"], pv["largeur"])
        dalle("pavage", "sol_pavage", min(ua, ub), max(ua, ub), min(wa, wb), max(wa, wb))

# pelouses de la cour
for r in CH["pelouses"]["liste"]:
    dalle("pelouse", "sol_pelouse", *r, dz=0.09)

# caisses à orangers devant la façade sur le parc
for u, w in CH.get("decor", {}).get("orangers", []):
    zg = ground(u, w)
    box_uw("caisse", u - 0.33, u + 0.33, w - 0.33, w + 0.33, zg - 0.1, zg + 0.62)
    for su in (-1, 1):
        for sw in (-1, 1):
            box_uw("caisse", u + su * 0.33 - 0.05, u + su * 0.33 + 0.05, w + sw * 0.33 - 0.05, w + sw * 0.33 + 0.05, zg - 0.1, zg + 0.7)
            lathe("caisse", u + su * 0.33, w + sw * 0.33, zg + 0.7, [(0.05, 0), (0.06, 0.04), (0, 0.12)], n=8)
    lathe("cep", u, w, zg + 0.6, [(0.04, 0), (0.035, 0.45)], n=6)
    lathe("haie", u, w, zg + 0.75, [(0.0001, 0), (0.35, 0.1), (0.5, 0.35), (0.48, 0.6), (0.3, 0.85), (0, 0.95)], n=9)

# cheminées (positions relevées sur LiDAR et photos)
for u, w, top, lu, lw in CH["cheminees"]["liste"]:
    zt = SOL + top
    box_uw("cheminee", u - lu / 2, u + lu / 2, w - lw / 2, w + lw / 2, max(zt - 6, SOL + 3), zt - 0.22)
    box_uw("pierre_claire", u - lu / 2 - 0.07, u + lu / 2 + 0.07, w - lw / 2 - 0.07, w + lw / 2 + 0.07, zt - 0.22, zt - 0.08)
    box_uw("cheminee", u - lu / 2 + 0.1, u + lu / 2 - 0.1, w - lw / 2 + 0.1, w + lw / 2 - 0.1, zt - 0.08, zt)

# ---------------------------------------------------------------- grille de la cour, piliers, portail, haies
cl = CH["cloture_cour"]
cw = cl["w"]
Fc = type("Fc", (), {"uw": staticmethod(lambda s, d: (s, cw + d)),
                     "xyz": staticmethod(lambda s, d, z: P(s, cw + d, z))})


def pot_a_feu(u, w, z, k=1.0):
    prof = [(0.2, 0), (0.2, 0.06), (0.11, 0.1), (0.09, 0.18), (0.2, 0.25), (0.25, 0.37), (0.22, 0.48), (0.14, 0.54),
            (0.17, 0.58), (0.07, 0.64), (0.1, 0.72), (0.06, 0.8), (0.03, 0.9), (0, 0.98)]
    lathe("pierre_claire", u, w, z, [(r * k, h * k) for r, h in prof])


piliers = [(u, sz, h, False) for u, sz, h in cl["piliers"]] + [(u, sz, h, True) for u, sz, h in cl["piliers_portail"]]
for u, sz, h, grand in piliers:
    zg = ground(u, cw)
    box_uw("pierre_claire", u - sz / 2, u + sz / 2, cw - sz / 2, cw + sz / 2, zg - 0.3, zg + h - 0.22)
    box_uw("pierre_claire", u - sz / 2 - 0.07, u + sz / 2 + 0.07, cw - sz / 2 - 0.07, cw + sz / 2 + 0.07, zg + h - 0.22, zg + h - 0.06)
    box_uw("pierre_claire", u - sz / 2 + 0.05, u + sz / 2 - 0.05, cw - sz / 2 + 0.05, cw + sz / 2 - 0.05, zg + h - 0.06, zg + h)
    pot_a_feu(u, cw, zg + h, 1.25 if grand else 0.85)

gate = sorted(piliers, key=lambda q: q[0])
g0 = min(q[0] + q[1] / 2 for q in piliers if q[3])
g1 = max(q[0] - q[1] / 2 for q in piliers if q[3])
bornes = [cl["de_u"]] + [q[0] for q in gate] + [cl["a_u"]]
demi = {q[0]: q[1] / 2 for q in gate}
for a, b in zip(bornes, bornes[1:]):
    if a >= g0 - 1 and b <= g1 + 1 and any(q[3] for q in gate if q[0] == a) and any(q[3] for q in gate if q[0] == b):
        continue  # ouverture du portail
    s0, s1 = a + demi.get(a, 0), b - demi.get(b, 0)
    zg = max(ground(s0, cw), ground(s1, cw))
    ztop = zg + cl["mur_hauteur"]
    fbox("mur", Fc, s0, s1, -0.22, 0.22, zg - 0.4, ztop - 0.08)
    fbox("pierre_claire", Fc, s0, s1, -0.27, 0.27, ztop - 0.08, ztop)
    zh = zg + cl["grille_hauteur"]
    seg3d("fer", Fc.xyz(s0, 0, ztop + 0.08), Fc.xyz(s1, 0, ztop + 0.08), 0.02)
    seg3d("fer", Fc.xyz(s0, 0, zh - 0.12), Fc.xyz(s1, 0, zh - 0.12), 0.02)
    n = int((s1 - s0) / 0.13)
    for i in range(1, n):
        s = s0 + (s1 - s0) * i / n
        seg3d("fer", Fc.xyz(s, 0, ztop), Fc.xyz(s, 0, zh), 0.011)
        seg3d("fer", Fc.xyz(s, 0, zh), Fc.xyz(s, 0, zh + 0.09), 0.022)  # pointe

# vantaux du portail, ouverts vers la cour
zg = ground((g0 + g1) / 2, cw)
L = (g1 - g0) / 2 - 0.03
ang = math.radians(cl["portail_ouvert_deg"])
for hinge, sgn in ((g0 + 0.03, 1), (g1 - 0.03, -1)):
    du, dw = sgn * math.cos(ang), -math.sin(ang)
    pt = lambda x, z: P(hinge + du * x, cw + dw * x, z)
    Hx = lambda x: zg + 2.25 + 0.75 * (x / L) ** 2  # couronnement qui monte vers le milieu
    seg3d("fer", pt(0, zg + 0.1), pt(L, zg + 0.1), 0.03)
    seg3d("fer", pt(0, zg + 1.0), pt(L, zg + 1.0), 0.025)
    seg3d("fer", pt(0, zg + 0.08), pt(0, Hx(0) + 0.1), 0.04)
    seg3d("fer", pt(L, zg + 0.08), pt(L, Hx(L) + 0.05), 0.03)
    xs = [L * i / 10 for i in range(11)]
    for x0, x1 in zip(xs, xs[1:]):
        seg3d("fer", pt(x0, Hx(x0)), pt(x1, Hx(x1)), 0.022)
        seg3d("fer", pt(x0, zg + 1.9), pt(x1, zg + 1.9), 0.015)
    n = int(L / 0.12)
    for i in range(1, n):
        x = L * i / n
        seg3d("fer", pt(x, zg + 0.1), pt(x, Hx(x)), 0.011)
    for i in range(1, 4):  # volutes stylisées entre les deux traverses hautes
        x = L * i / 4
        for k in range(8):
            a0, a1 = 2 * math.pi * k / 8, 2 * math.pi * (k + 1) / 8
            seg3d("fer", pt(x + 0.16 * math.cos(a0), zg + 2.07 + 0.13 * math.sin(a0)),
                  pt(x + 0.16 * math.cos(a1), zg + 2.07 + 0.13 * math.sin(a1)), 0.01)

for hz in cl["haies"]:
    for a, b in ((cl["de_u"] + 0.3, g0 - 0.6), (g1 + 0.6, cl["a_u"] - 0.3)):
        n = max(1, round((b - a) / 1.5))
        for i in range(n):
            s0, s1 = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
            zg = ground((s0 + s1) / 2, cw + hz["recul"])
            j = ((i * 29) % 7) / 7 * 0.08
            fbox("haie", Fc, s0, s1 + 0.02, hz["recul"] - hz["largeur"] / 2, hz["recul"] + hz["largeur"] / 2, zg - 0.3, zg + hz["hauteur"] + j)

# ---------------------------------------------------------------- autres bâtiments (ferme, village) : volumes neutres
for it in S["autres"]:
    bm_m, bm_t = B("ferme_mur", "ferme"), B("ferme_toit", "ferme")
    pts = [tuple(p) for p in it["pts"]]
    if it["toit"] == "deux_pans":
        r = [Vector((*p, 0)) for p in it["rect"]]
        if (r[1] - r[0]).length < (r[2] - r[1]).length:  # faîtage parallèle au grand côté
            r = r[1:] + r[:1]
        lo = [bm_m.verts.new((v.x, v.y, it["base"])) for v in r]
        hi = [bm_m.verts.new((v.x, v.y, it["egout"])) for v in r]
        m0, m1 = (r[0] + r[3]) / 2, (r[1] + r[2]) / 2
        g0v, g1v = bm_m.verts.new((m0.x, m0.y, it["faite"])), bm_m.verts.new((m1.x, m1.y, it["faite"]))
        for i in range(4):
            face(bm_m, (lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]))
        face(bm_m, lo[::-1])
        face(bm_m, (hi[1], hi[2], g1v))  # pignons
        face(bm_m, (hi[3], hi[0], g0v))
        e = 0.3
        ax = (m1 - m0).normalized()
        for a, b in ((0, 1), (2, 3)):  # pans de toit avec débord
            pa, pb = r[a] - ax * e if a == 0 else r[a] + ax * e, r[b] + ax * e if b == 1 else r[b] - ax * e
            ga, gb = (m0 - ax * e, m1 + ax * e) if a == 0 else (m1 + ax * e, m0 - ax * e)
            vs = [bm_t.verts.new((q.x, q.y, z)) for q, z in ((pa, it["egout"]), (pb, it["egout"]), (gb, it["faite"]), (ga, it["faite"]))]
            vs2 = [bm_t.verts.new((v.co.x, v.co.y, v.co.z + 0.12)) for v in vs]
            solid(bm_t, [vs, vs2])
    else:
        prism_uw_xy = lambda bm, z0, z1: solid(bm, [[bm.verts.new((x, y, z0)) for x, y in pts], [bm.verts.new((x, y, z1)) for x, y in pts]])
        prism_uw_xy(bm_m, it["base"], it["egout"])
        prism_uw_xy(bm_t, it["egout"], it["faite"])

export("batiments")
