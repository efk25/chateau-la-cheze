"""Outils de géométrie communs aux scripts Blender (château, salle de billard).

Repère Blender : x = est, y = nord, z = altitude - origin_alt.
Repère du château : u le long du corps de logis, w le long des ailes (voir tools/chateau.json).
Les maillages sont accumulés par (groupe, matériau) : un objet par matériau, peu d'appels de dessin.
"""
import bpy, bmesh, json, math, pathlib
from mathutils import Vector

ROOT = pathlib.Path(__file__).resolve().parents[2]
CH = json.loads((ROOT / "tools/chateau.json").read_text())
S = json.loads((ROOT / "data/processed/scene.json").read_text())
CFG = json.loads((ROOT / "tools/config.json").read_text())
OUT = ROOT / "public/assets/models"
OUT.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)

A = math.radians(CH["angle_deg"])
CA, SA = math.cos(A), math.sin(A)
SOL = CH["sol_alt"] - CFG["origin_alt"]  # sol de la cour, en z Blender


def P(u, w, z):
    return (u * CA + w * SA, u * SA - w * CA, z)


G = S["sol_grille"]


def ground(u, w):
    """Sol LiDAR (z Blender) au point (u, w), interpolé."""
    fu = min(max((u - G["u0"]) / G["pas"], 0), G["nu"] - 1.001)
    fw = min(max((w - G["w0"]) / G["pas"], 0), G["nw"] - 1.001)
    iu, iw = int(fu), int(fw)
    tu, tw = fu - iu, fw - iw
    z = lambda a, b: G["z"][(iw + b) * G["nu"] + iu + a]
    return (z(0, 0) * (1 - tu) + z(1, 0) * tu) * (1 - tw) + (z(0, 1) * (1 - tu) + z(1, 1) * tu) * tw


# ---------------------------------------------------------------- matériaux
def material(name, hexcol, rough=0.85, metal=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    h = hexcol.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    bsdf.inputs["Base Color"].default_value = (*lin, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    m.use_backface_culling = True  # faces simples dans le glTF (les volumes sont fermés, normales recalculées)
    return m


MAT = {}


def mat(name, hexcol, rough=0.85, metal=0.0, emit=0.0):
    """Déclare un matériau (couleur hexadécimale sRGB)."""
    m = material(name, hexcol, rough, metal)
    if emit:
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Emission Color"].default_value = bsdf.inputs["Base Color"].default_value
        bsdf.inputs["Emission Strength"].default_value = emit
    MAT[name] = m
    return m

# ---------------------------------------------------------------- accumulateurs (un bmesh par groupe et matériau)
ACC = {}


GROUPE = ["chateau"]  # groupe par défaut (modifiable par le script appelant)


def B(mat, group=None):
    group = group or GROUPE[0]
    key = (group, mat)
    if key not in ACC:
        ACC[key] = bmesh.new()
    return ACC[key]


def face(bm, vs):
    try:
        return bm.faces.new(vs)
    except ValueError:  # face déjà présente (géométrie dégénérée) : on l'ignore
        return None


def solid(bm, loops, cap0=True, cap1=True):
    """Relie des boucles de sommets de même taille (fermées) et bouche les extrémités."""
    k = len(loops[0])
    for a, b in zip(loops, loops[1:]):
        for i in range(k):
            j = (i + 1) % k
            face(bm, (a[i], a[j], b[j], b[i]))
    if cap0:
        face(bm, loops[0][::-1])
    if cap1:
        face(bm, loops[-1])


def prism_uw(mat, pts, z0, z1, tops=None, group=None):
    """Prisme vertical sur un contour (u, w) ; tops = hauteur par sommet (option)."""
    bm = B(mat, group)
    lo = [bm.verts.new(P(u, w, z0)) for u, w in pts]
    hi = [bm.verts.new(P(u, w, tops[i] if tops else z1)) for i, (u, w) in enumerate(pts)]
    solid(bm, [lo, hi])


def rect(u0, u1, w0, w1, e=0.0):
    return [(u0 - e, w0 - e), (u1 + e, w0 - e), (u1 + e, w1 + e), (u0 - e, w1 + e)]


def box_uw(mat, u0, u1, w0, w1, z0, z1, group=None):
    prism_uw(mat, rect(min(u0, u1), max(u0, u1), min(w0, w1), max(w0, w1)), z0, z1, group=group)


def seg3d(mat, a, b, r, group=None):
    """Barre de section carrée (demi-côté r) entre deux points xyz."""
    a, b = Vector(a), Vector(b)
    t = b - a
    if t.length < 1e-4:
        return
    up = Vector((0, 0, 1)) if abs(t.normalized().z) < 0.95 else Vector((1, 0, 0))
    n1 = t.cross(up).normalized() * r
    n2 = t.cross(n1).normalized() * r
    bm = B(mat, group)
    sq = [n1 + n2, n1 - n2, -n1 - n2, -n1 + n2]
    solid(bm, [[bm.verts.new(a + q) for q in sq], [bm.verts.new(b + q) for q in sq]])


def lathe(mat, u, w, z0, prof, n=14, group=None):
    """Solide de révolution ; prof = [(rayon, hauteur)] de bas en haut."""
    bm = B(mat, group)
    x, y, _ = P(u, w, 0)
    loops = []
    for r, h in prof:
        if r < 1e-4:
            loops.append([bm.verts.new((x, y, z0 + h))])
        else:
            loops.append([bm.verts.new((x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n), z0 + h)) for i in range(n)])
    for a, b in zip(loops, loops[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for i in range(n):
                face(bm, (a[0], b[i], b[(i + 1) % n]))
        elif len(b) == 1:
            for i in range(n):
                face(bm, (a[i], a[(i + 1) % n], b[0]))
        else:
            for i in range(n):
                face(bm, (a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    if len(loops[0]) > 1:
        face(bm, loops[0][::-1])
    if len(loops[-1]) > 1:
        face(bm, loops[-1])

def extrude(mat, F, poly, d0, d1, group=None):
    """Polygone (s, z) dans le plan de façade, extrudé de d0 à d1."""
    bm = B(mat, group)
    solid(bm, [[bm.verts.new(F.xyz(s, d0, z)) for s, z in poly], [bm.verts.new(F.xyz(s, d1, z)) for s, z in poly]])


def fbox(mat, F, s0, s1, d0, d1, z0, z1):
    extrude(mat, F, [(s0, z0), (s1, z0), (s1, z1), (s0, z1)], d0, d1)


def ellipse(cs, cz, rx, rz, a0=0.0, a1=2 * math.pi, n=20):
    return [(cs + rx * math.cos(a0 + (a1 - a0) * i / n), cz + rz * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + (0 if a1 - a0 >= 2 * math.pi - 1e-6 else 1))]


def ring(mat, F, cs, cz, rx, rz, t, d0, d1, a0=0.0, a1=2 * math.pi, n=20):
    """Anneau (ou arc) d'épaisseur t : cadre d'oculus, archivolte."""
    full = a1 - a0 >= 2 * math.pi - 1e-6
    inner = ellipse(cs, cz, rx, rz, a0, a1, n)
    outer = ellipse(cs, cz, rx + t, rz + t, a0, a1, n)
    m = len(inner) if full else len(inner) - 1
    for i in range(m):
        j = (i + 1) % len(inner)
        extrude(mat, F, [inner[i], inner[j], outer[j], outer[i]], d0, d1)


def roof_edge(mat, F, pts, t, d0, d1):
    """Rive de toit : suit la ligne (s, z) pts, épaisseur t vers le haut/l'extérieur."""
    for (s0, z0), (s1, z1) in zip(pts, pts[1:]):
        ln = math.hypot(s1 - s0, z1 - z0)
        ns, nz = -(z1 - z0) / ln * t, (s1 - s0) / ln * t
        if nz < 0:
            ns, nz = -ns, -nz
        extrude(mat, F, [(s0, z0), (s1, z1), (s1 + ns, z1 + nz), (s0 + ns, z0 + nz)], d0, d1)


def export(name, blend=True):
    """Crée un objet par (groupe, matériau), corrige les normales et exporte en glTF."""
    cols = {}
    for (group, m), bm in ACC.items():
        if group not in cols:
            cols[group] = bpy.data.collections.new(group)
            bpy.context.scene.collection.children.link(cols[group])
        bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if not f.tag])  # faces marquées : déjà orientées
        me = bpy.data.meshes.new(f"{group}_{m}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(MAT[m])
        for poly in me.polygons:
            poly.use_smooth = False
        ob = bpy.data.objects.new(f"{group}_{m}", me)
        cols[group].objects.link(ob)
        print(f"{ob.name:32s} {len(me.polygons):7d} faces")
    ACC.clear()
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / f"data/processed/{name}.blend"))
    bpy.ops.export_scene.gltf(filepath=str(OUT / f"{name}.glb"), export_format="GLB", export_apply=True,
                              export_yup=True, export_normals=True, export_materials="EXPORT")
    print("OK →", OUT / f"{name}.glb")


# ---------------------------------------------------------------- intérieurs : données pour la visite
# repère three.js : x = x Blender, y = z Blender, z = -y Blender
def t3(u, w):
    x, y, _ = P(u, w, 0)
    return [round(x, 3), round(-y, 3)]


def vue(u, w, tu, tw):
    (x, z), (tx, tz) = t3(u, w), t3(tu, tw)
    return {"x": x, "z": z, "yaw": round(math.atan2(-(tx - x), -(tz - z)), 4)}


def hot(u, w, r):
    x, z = t3(u, w)
    return {"x": x, "z": z, "r": r}


def lumieres_json(lst):
    """[(xyz Blender, intensité, portée)] -> lumières three.js"""
    return [{"x": round(p[0], 3), "y": round(p[2], 3), "z": round(-p[1], 3), "intensite": i, "portee": d} for p, i, d in lst]


def ecrire_interieur(entry):
    """Ajoute ou remplace un intérieur (même id) dans public/assets/data/interieurs.json."""
    f = ROOT / "public/assets/data/interieurs.json"
    data = json.loads(f.read_text()) if f.exists() else []
    data = [d for d in data if d["id"] != entry["id"]] + [entry]
    data.sort(key=lambda d: d["id"])
    f.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print("→", f.relative_to(ROOT), [d["id"] for d in data])
