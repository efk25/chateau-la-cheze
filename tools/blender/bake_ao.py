"""Occlusion ambiante précalculée (Cycles, processeur, peu d'échantillons) : extérieur du château et intérieurs.

Usage : blender -b --factory-startup --python tools/blender/bake_ao.py [-- <modèle>]
  modèle : batiments (par défaut), rez_de_chaussee, premier_etage ou colombier
Entrée : data/processed/<modèle>.blend (écrit par build_models.py, build_logis.py, build_colombier.py)
Pour un intérieur : <modèle>.glb ré-exporté avec ses 2 jeux d'UV et data/processed/ao_<modèle>.png
(portée de l'occlusion réduite à 1 m : coins des pièces, dessous des meubles), sans le sol extérieur.
Sorties :
  public/assets/models/batiments.glb   ré-exporté avec 2 jeux d'UV :
      TEXCOORD_0 = projection « boîte » en mètres (motif des textures PBR),
      TEXCOORD_1 = atlas d'occlusion ;
  data/processed/ao_batiments.png     occlusion des bâtiments (atlas) ;
  data/processed/ao_sol.png           occlusion portée sur le terrain autour du château (vue de dessus) ;
  public/assets/data/ao.json           emprise de ao_sol en coordonnées three.js.
La compression en KTX2 est faite ensuite par tools/build_textures.mjs (étape « ao »).
"""
import bpy, bmesh, json, math, pathlib, struct, sys, time
from mathutils import Vector

ROOT = pathlib.Path(__file__).resolve().parents[2]
PROC = ROOT / "data/processed"
NOM = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "batiments"
DEHORS = NOM == "batiments"
bpy.ops.wm.open_mainfile(filepath=str(PROC / f"{NOM}.blend"))
sc = bpy.context.scene
t0 = time.time()

ATLAS = 2048 if NOM == "colombier" else 4096   # px ; précalcul en 4K, réduit en 2K à la compression (moins de bruit)
SOL_PX, SOL_HALF = 1024, 110.0   # occlusion au sol : carré de 220 m centré sur le château (~21 cm par pixel)
SANS_AO = (("vitre", "fer", "lanterne", "haie", "cep", "treille") if DEHORS   # petits objets ou matériaux émissifs
           else ("jour", "ampoule", "cristal", "vitrail", "abat_jour", "ecran"))
PORTEE = 6.0 if DEHORS else 1.0   # portée de l'occlusion (m)

objs = [o for o in sc.objects if o.type == "MESH"]


def uv_boite(ob):
    """UV en mètres dans le plan de chaque face : les motifs (pierres, ardoises, tuiles) suivent la pente des toits."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        if abs(n.z) > 0.9:   # sol, dessus : x, y du monde
            a, b = Vector((1, 0, 0)), Vector((0, 1, 0))
        else:                # murs, pans de toit : horizontale du plan, puis ligne de plus grande pente
            a = Vector((-n.y, n.x, 0)).normalized()
            b = n.cross(a).normalized()
            if b.z < 0:
                b = -b
        for lp in f.loops:
            co = lp.vert.co
            lp[uv].uv = (co.dot(a), co.dot(b))
    bm.to_mesh(me)
    bm.free()


for ob in objs:
    while ob.data.uv_layers:
        ob.data.uv_layers.remove(ob.data.uv_layers[0])
    ob.data.uv_layers.new(name="UVMap")
    uv_boite(ob)

# ---------------------------------------------------------------- atlas d'occlusion (2e jeu d'UV)
def grandes_faces(ob):
    """Intérieurs : seules les surfaces assez grandes (murs, sols, plafonds, meubles) reçoivent l'occlusion ;
    les milliers de petites pièces (joints, moulures fines, bibelots) prendraient toute la place de l'atlas."""
    ps = ob.data.polygons
    return DEHORS or (len(ps) and sum(p.area for p in ps) / len(ps) >= 0.03)


bake = [o for o in objs if not any(k in o.name for k in SANS_AO) and grandes_faces(o)]
for ob in bake:
    lm = ob.data.uv_layers.new(name="lightmap")
    ob.data.uv_layers.active = lm
bpy.ops.object.select_all(action="DESELECT")
for ob in bake:
    ob.select_set(True)
bpy.context.view_layer.objects.active = bake[0]
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0015, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
bpy.ops.uv.pack_islands(margin=0.0015, rotate=True)
bpy.ops.object.mode_set(mode="OBJECT")
print(f"atlas : {len(bake)} objets, {sum(len(o.data.polygons) for o in bake)} faces ({time.time() - t0:.0f} s)")

# ---------------------------------------------------------------- sol autour du château (occlusion portée)
def sol_exterieur():
    global sol
    meta = json.loads((ROOT / "public/assets/terrain/terrain.json").read_text())
    n, size = meta["n"], meta["size"]
    hb = (ROOT / "public/assets/terrain/height.bin").read_bytes()
    H = struct.unpack(f"<{n * n}f", hb)
    step = size / (n - 1)


    def h_at(x, z):   # repère three.js (x est, z sud)
        fx = min(max((x + size / 2) / step, 0), n - 1.001)
        fz = min(max((z + size / 2) / step, 0), n - 1.001)
        i, j = int(fx), int(fz)
        u, v = fx - i, fz - j
        a, b, c, d = H[j * n + i], H[j * n + i + 1], H[(j + 1) * n + i], H[(j + 1) * n + i + 1]
        return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


    K = 220   # 1 m entre sommets
    me = bpy.data.meshes.new("ao_sol")
    bm = bmesh.new()
    vs = [[bm.verts.new((-SOL_HALF + 2 * SOL_HALF * i / K, -(-SOL_HALF + 2 * SOL_HALF * j / K),
                         h_at(-SOL_HALF + 2 * SOL_HALF * i / K, -SOL_HALF + 2 * SOL_HALF * j / K) + 0.02))
           for i in range(K + 1)] for j in range(K + 1)]
    for j in range(K):
        for i in range(K):
            bm.faces.new((vs[j][i], vs[j + 1][i], vs[j + 1][i + 1], vs[j][i + 1]))
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            x, yb = lp.vert.co.x, lp.vert.co.y   # yb = -z three.js
            lp[uvl].uv = ((x + SOL_HALF) / (2 * SOL_HALF), (yb + SOL_HALF) / (2 * SOL_HALF))
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    sol = bpy.data.objects.new("ao_sol", me)
    sc.collection.objects.link(sol)
    for p in me.polygons:
        if p.normal.z < 0:
            p.flip()


if DEHORS:
    sol_exterieur()

# ---------------------------------------------------------------- précalcul (Cycles, CPU)
if not sc.world:
    sc.world = bpy.data.worlds.new("monde")
sc.world.light_settings.distance = PORTEE
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 24
sc.render.bake.margin = 6


def cuire(cibles, img):
    mats = []
    for ob in cibles:
        for slot in ob.material_slots:
            m = slot.material
            if not m.use_nodes:
                m.use_nodes = True
            nd = m.node_tree.nodes.new("ShaderNodeTexImage")
            nd.image = img
            m.node_tree.nodes.active = nd
            mats.append((m, nd))
    bpy.ops.object.select_all(action="DESELECT")
    for ob in cibles:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = cibles[0]
    bpy.ops.object.bake(type="AO")
    for m, nd in mats:
        m.node_tree.nodes.remove(nd)


img = bpy.data.images.new(f"ao_{NOM}", ATLAS, ATLAS, alpha=False)
img.colorspace_settings.name = "Non-Color"
cuire(bake, img)
img.filepath_raw = str(PROC / f"ao_{NOM}.png")
img.file_format = "PNG"
img.save()
print(f"occlusion de {NOM} : {time.time() - t0:.0f} s")

if DEHORS:
    sol.data.materials.append(bpy.data.materials.new("ao_sol"))
    img2 = bpy.data.images.new("ao_sol", SOL_PX, SOL_PX, alpha=False)
    img2.colorspace_settings.name = "Non-Color"
    cuire([sol], img2)
    img2.filepath_raw = str(PROC / "ao_sol.png")
    img2.file_format = "PNG"
    img2.save()
    bpy.data.objects.remove(sol)
    (ROOT / "public/assets/data/ao.json").write_text(json.dumps({"sol": {"x0": -SOL_HALF, "z0": -SOL_HALF, "taille": 2 * SOL_HALF}}))
    print(f"occlusion au sol : {time.time() - t0:.0f} s")

# ---------------------------------------------------------------- ré-export (UVMap → TEXCOORD_0, lightmap → TEXCOORD_1)
for ob in objs:
    ob.data.uv_layers.active = ob.data.uv_layers["UVMap"]
    ob.data.uv_layers["UVMap"].active_render = True
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.export_scene.gltf(filepath=str(ROOT / f"public/assets/models/{NOM}.glb"), export_format="GLB", export_apply=True,
                          export_yup=True, export_normals=True, export_materials="EXPORT", export_texcoords=True)
print("OK →", ROOT / f"public/assets/models/{NOM}.glb", f"({time.time() - t0:.0f} s)")
