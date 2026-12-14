"""Génère les modèles 3D des bâtiments dans Blender (mode headless) et les exporte en glTF.

Usage : blender -b --factory-startup --python tools/blender/build_models.py
Entrée : data/processed/scene.json (cf. tools/analyze_buildings.py)
Sortie : public/assets/models/batiments.glb  (+ batiments.blend pour inspection manuelle)

Repère Blender : x = est, y = nord, z = altitude relative (l'export glTF convertit en Y-haut).
"""
import bpy, bmesh, json, math, pathlib
from mathutils import Vector

ROOT = pathlib.Path(__file__).resolve().parents[2]
S = json.loads((ROOT / "data/processed/scene.json").read_text())
OUT = ROOT / "public/assets/models"
OUT.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------- matériaux
def material(name, hexcol, rough=0.85):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    h = hexcol.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    bsdf.inputs["Base Color"].default_value = (*lin, 1)
    bsdf.inputs["Roughness"].default_value = rough
    return m


MAT = {k: material(k, v) for k, v in S["materiaux"].items()}
MAT["ferme_mur"] = material("ferme_mur", "#d8d2c6")
MAT["ferme_toit"] = material("ferme_toit", "#8e8a86")


# ---------------------------------------------------------------- utilitaires
def new_obj(name, bm, mats, collection):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = False
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    return ob


def coll(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def prism(bm, pts, z0, z1, mat_index=0, top=True, bottom=False, tops=None):
    """Prisme vertical sur le contour pts (sens quelconque). tops = hauteur par sommet (option)."""
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area < 0:
        pts = pts[::-1]
        tops = tops[::-1] if tops else None
    lo = [bm.verts.new((x, y, z0)) for x, y in pts]
    hi = [bm.verts.new((x, y, (tops[i] if tops else z1))) for i, (x, y) in enumerate(pts)]
    k = len(pts)
    for i in range(k):
        f = bm.faces.new((lo[i], lo[(i + 1) % k], hi[(i + 1) % k], hi[i]))
        f.material_index = mat_index
    if top:
        f = bm.faces.new(hi)
        f.material_index = mat_index
    if bottom:
        f = bm.faces.new(lo[::-1])
        f.material_index = mat_index
    return hi


def ccw(pts):
    a = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))
    return pts if a > 0 else pts[::-1]


def ring_roof(bm, rings, mat_index):
    """Toit par anneaux : chaque anneau = rectangle (4 coins, même ordre) à une hauteur.
    Le dernier peut être dégénéré (faîtage ou pointe)."""
    first = rings[0]["pts"]
    flip = sum(first[i][0] * first[(i + 1) % 4][1] - first[(i + 1) % 4][0] * first[i][1] for i in range(4)) < 0
    loops = []
    for r in rings:
        pts = r["pts"][::-1] if flip else r["pts"]
        loops.append([bm.verts.new((x, y, r["z"])) for x, y in pts])
    # sous-face de l'avant-toit
    f = bm.faces.new(loops[0][::-1])
    f.material_index = mat_index
    for a, b in zip(loops, loops[1:]):
        for i in range(4):
            j = (i + 1) % 4
            quad = [a[i], a[j], b[j], b[i]]
            co = [v.co.copy() for v in quad]
            if (co[2] - co[3]).length < 1e-3:  # anneau supérieur réduit : triangle
                f = bm.faces.new((a[i], a[j], b[i]))
            else:
                f = bm.faces.new(quad)
            f.material_index = mat_index
    top = loops[-1]
    co = [v.co for v in top]
    if (co[0] - co[1]).length > 1e-3 and (co[1] - co[2]).length > 1e-3:
        f = bm.faces.new(top)
        f.material_index = mat_index
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-3)


# ---------------------------------------------------------------- château
C = coll("chateau")
for p in S["chateau"]:
    bm = bmesh.new()
    if p["toit"] == "appentis":
        prism(bm, p["murs"], p["base"], 0, 0, tops=p["hauts"])
        new_obj(p["id"], bm, [MAT["mur"]], C)
        top = [(x, y, h + 0.02) for (x, y), h in zip(p["murs"], p["hauts"])]
        bmt = bmesh.new()
        vs = [bmt.verts.new(v) for v in top]
        bmt.faces.new(vs if sum(top[i][0] * top[(i + 1) % 4][1] - top[(i + 1) % 4][0] * top[i][1] for i in range(4)) > 0 else vs[::-1])
        bmesh.ops.solidify(bmt, geom=bmt.faces[:], thickness=0.15)
        new_obj(p["id"] + "_toit", bmt, [MAT[p["couverture"]]], C)
        continue
    prism(bm, p["murs"], p["base"], p["hauteur_murs"], 0, top=(p["toit"] == "plat"))
    if "avant_corps" in p:
        prism(bm, p["avant_corps"], p["base"], p["hauteur_murs"] - 0.2, 0)
    ob = new_obj(p["id"] + "_murs", bm, [MAT["mur"]], C)
    if p["toit"] == "anneaux":
        bm = bmesh.new()
        ring_roof(bm, p["anneaux"], 0)
        new_obj(p["id"] + "_toit", bm, [MAT[p["couverture"]]], C)
    elif p["toit"] == "plat":
        bm = bmesh.new()
        pts = ccw(p["murs"])
        prism(bm, pts, p["hauteur_murs"], p["hauteur_murs"] + 0.35, 0)
        new_obj(p["id"] + "_acrotere", bm, [MAT[p["couverture"]]], C)

for i, c in enumerate(S["cheminees"]):
    bm = bmesh.new()
    a = math.radians(c["angle"])
    hx, hy = c["l"] * 0.65, c["l"] * 0.4
    pts = [(c["x"] + dx * math.cos(a) - dy * math.sin(a), c["y"] + dx * math.sin(a) + dy * math.cos(a))
           for dx, dy in [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]]
    prism(bm, pts, c["z_bas"], c["z_haut"], 0)
    new_obj(f"cheminee_{i:02d}", bm, [MAT["cheminee"]], C)

# clôture de la cour : mur bahut + piliers + barreaux, portail central ouvert (SUPPOSE)
cl = S["cloture"]
a, b = Vector((*cl["de"], 0)), Vector((*cl["a"], 0))
d = (b - a)
L = d.length
d.normalize()
nrm = Vector((-d.y, d.x, 0))
z0 = cl["base"] - 0.2
g = cl.get("portail", 0) / 2
segs = [(0, L / 2 - g), (L / 2 + g, L)] if g else [(0, L)]


def quad(c0, sx, sy):
    return [(c0.x + dx * d.x + dy * nrm.x, c0.y + dx * d.y + dy * nrm.y) for dx, dy in [(-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy)]]


bm = bmesh.new()
bars = bmesh.new()
for s0, s1 in segs:
    mid = a + d * ((s0 + s1) / 2)
    prism(bm, quad(mid, (s1 - s0) / 2, 0.25), z0, z0 + 0.8, 0)
    nb = int((s1 - s0) / 0.14)
    for k in range(nb):
        prism(bars, quad(a + d * (s0 + (s1 - s0) * (k + 0.5) / nb), 0.02, 0.02), z0 + 0.8, z0 + 1.85, 0)
    prism(bars, quad(mid, (s1 - s0) / 2, 0.03), z0 + 1.78, z0 + 1.86, 0)
npil = cl["nb_piliers"]
for k in range(npil):
    t = L * k / (npil - 1)
    if g and abs(t - L / 2) < g + 0.5:
        continue
    prism(bm, quad(a + d * t, 0.3, 0.3), z0, z0 + 2.1, 0)
if g:  # piliers du portail, plus forts
    for t in (L / 2 - g - 0.35, L / 2 + g + 0.35):
        prism(bm, quad(a + d * t, 0.4, 0.4), z0, z0 + 2.7, 0)
new_obj("cloture_mur", bm, [MAT["mur"]], C)
new_obj("cloture_grille", bars, [MAT["grille"]], C)

# ---------------------------------------------------------------- abords
AB = coll("abords")
MAT["eau"] = material("eau", "#2b3a40", 0.2)


def cylinder(bm, cx, cy, r, z0, z1, seg=24, r_in=None):
    """Cylindre plein, ou tube si r_in est donné."""
    ring = lambda rad, z: [bm.verts.new((cx + rad * math.cos(2 * math.pi * k / seg), cy + rad * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)]
    ob, ot = ring(r, z0), ring(r, z1)
    for k in range(seg):
        bm.faces.new((ob[k], ob[(k + 1) % seg], ot[(k + 1) % seg], ot[k]))
    if r_in:
        ib, it = ring(r_in, z0), ring(r_in, z1)
        for k in range(seg):
            bm.faces.new((ib[(k + 1) % seg], ib[k], it[k], it[(k + 1) % seg]))
            bm.faces.new((ot[k], ot[(k + 1) % seg], it[(k + 1) % seg], it[k]))
    else:
        bm.faces.new(ot)


for ab in S.get("abords", []):
    if ab["type"] == "puits":
        x, y, z0, R = ab["x_est"], ab["y_nord"], ab["base"] - 0.2, ab["diametre"] / 2
        bm = bmesh.new()
        cylinder(bm, x, y, R, z0, z0 + 0.2 + ab["hauteur_margelle"], r_in=R - 0.28)
        new_obj("puits_margelle", bm, [MAT["mur"]], AB)
        bm = bmesh.new()
        cylinder(bm, x, y, R - 0.27, z0, z0 + 0.2 + ab["hauteur_margelle"] - 0.5)
        new_obj("puits_eau", bm, [MAT["eau"]], AB)
        # ferronnerie : deux montants et une arche (SUPPOSE)
        bm = bmesh.new()
        top = z0 + 0.2 + ab["hauteur_totale"]
        zm = z0 + 0.2 + ab["hauteur_margelle"]
        for sgn in (-1, 1):
            cylinder(bm, x + sgn * (R - 0.14), y, 0.035, zm, top - 0.35, seg=8)
        seg = 12
        for k in range(seg):
            a0, a1 = math.pi * k / seg, math.pi * (k + 1) / seg
            p0 = (x + (R - 0.14) * math.cos(a0), top - 0.35 + 0.35 * math.sin(a0))
            p1 = (x + (R - 0.14) * math.cos(a1), top - 0.35 + 0.35 * math.sin(a1))
            v = [bm.verts.new((p0[0], y - 0.03, p0[1])), bm.verts.new((p1[0], y - 0.03, p1[1])),
                 bm.verts.new((p1[0], y + 0.03, p1[1])), bm.verts.new((p0[0], y + 0.03, p0[1]))]
            bm.faces.new(v)
        cylinder(bm, x, y, 0.12, top - 0.62, top - 0.5, seg=12)  # poulie
        new_obj("puits_ferronnerie", bm, [MAT["grille"]], AB)

# ---------------------------------------------------------------- autres bâtiments (volumes neutres)
F = coll("ferme_et_alentours")
for it in S["autres"]:
    bm = bmesh.new()
    pts = [tuple(p) for p in it["pts"]]
    if it["toit"] == "deux_pans":
        r = [Vector((*p, 0)) for p in it["rect"]]
        e0, e1 = (r[1] - r[0]).length, (r[2] - r[1]).length
        if e0 < e1:  # faîtage parallèle au grand côté
            r = r[1:] + r[:1]
        prism(bm, [(v.x, v.y) for v in r], it["base"], it["egout"], 0, top=False)
        m0, m1 = (r[0] + r[3]) / 2, (r[1] + r[2]) / 2
        v = [bm.verts.new((p.x, p.y, it["egout"])) for p in r]
        ridge = [bm.verts.new((m0.x, m0.y, it["faite"])), bm.verts.new((m1.x, m1.y, it["faite"]))]
        area = sum(r[i].x * r[(i + 1) % 4].y - r[(i + 1) % 4].x * r[i].y for i in range(4))
        faces = [(v[0], v[1], ridge[1], ridge[0]), (v[2], v[3], ridge[0], ridge[1]), (v[1], v[2], ridge[1]), (v[3], v[0], ridge[0])]
        for fv in faces:
            f = bm.faces.new(fv if area > 0 else fv[::-1])
            f.material_index = 1 if len(fv) == 4 else 0
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-3)
    else:
        prism(bm, pts, it["base"], it["egout"], 0, top=False)
        prism(bm, pts, it["egout"], it["faite"], 1, top=True)
    new_obj("autre_" + it["id"][-6:], bm, [MAT["ferme_mur"], MAT["ferme_toit"]], F)

# recalcul des normales vers l'extérieur
for ob in bpy.data.objects:
    if ob.type == "MESH":
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(ob.data)
        bm.free()

bpy.ops.wm.save_as_mainfile(filepath=str(OUT.parent.parent.parent / "data/processed/batiments.blend"))
bpy.ops.export_scene.gltf(filepath=str(OUT / "batiments.glb"), export_format="GLB", export_apply=True,
                          export_yup=True, export_normals=True, export_materials="EXPORT")
print("OK →", OUT / "batiments.glb")
