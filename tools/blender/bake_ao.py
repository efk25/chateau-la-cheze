"""Précalcul dans Blender (Cycles, processeur) : occlusion ambiante de l'extérieur, lumière complète des intérieurs.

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


modeles = {o.data.name for o in objs if "cc0" in o}   # meubles CC0 : on garde leurs UV (textures du modèle)
objs_cc0 = [o for o in objs if o.data.name in modeles]
objs = [o for o in objs if o.data.name not in modeles]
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
# Meubles CC0 (fauteuils, canapés, guéridons) : ils reçoivent aussi la lumière précalculée, sinon ils restent
# éclairés en direct et paraissent plaqués sur la pièce. Copie propre à chaque meuble (sa place dans l'atlas),
# UV du modèle gardées en premier, atlas en second.
if not DEHORS:
    for ob in objs_cc0:
        if any(k in ob.name for k in SANS_AO) or any(k in ob.get("cc0", "") for k in ("Chandelier", "marble_bust")):
            continue
        ob.data = ob.data.copy()
        while len(ob.data.uv_layers) > 1:
            ob.data.uv_layers.remove(ob.data.uv_layers[-1])
        bake.append(ob)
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


def cuire(cibles, img, type="AO"):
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
    if type == "AO":
        bpy.ops.object.bake(type="AO")
    elif type == "INDIRECT":   # rebonds seuls
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"INDIRECT"})
    else:   # lumière seule (directe et rebonds), sans la couleur des matériaux
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"})
    for m, nd in mats:
        m.node_tree.nodes.remove(nd)


import os
# ---------------------------------------------------------------- lumière précalculée des intérieurs
# Soleil d'été par les fenêtres, lumière du ciel, lampes et lustres (positions et intensités de interieurs.json),
# rebonds sur les murs. Résultat : data/processed/lum_<modèle>.hdr, même atlas (2e jeu d'UV) que l'occlusion.
# Le soleil est celui de la visite (rendu.js) : 48° de hauteur, azimut 215°.
LUM_ECH = int(os.environ.get("LUM_ECH", "384"))   # assez pour que le débruitage ne laisse pas de taches
LUM_PX = int(os.environ.get("LUM_PX", "2048"))
ID_INT = {"rez_de_chaussee": "logis", "premier_etage": "etage", "colombier": "colombier"}


def debruiter(img, chemin):
    """Débruitage (Open Image Denoise, compositeur de Blender) de l'atlas précalculé, puis enregistrement en HDR."""
    sc.use_nodes = True
    nt = sc.node_tree
    nt.nodes.clear()
    src = nt.nodes.new("CompositorNodeImage")
    src.image = img
    dn = nt.nodes.new("CompositorNodeDenoise")
    dn.use_hdr = True
    dn.prefilter = "ACCURATE"
    out = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(src.outputs["Image"], dn.inputs["Image"])
    nt.links.new(dn.outputs["Image"], out.inputs["Image"])
    sc.render.resolution_x, sc.render.resolution_y = img.size
    sc.render.resolution_percentage = 100
    if not sc.camera:
        cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    moteur = sc.render.engine
    sc.render.engine = "BLENDER_WORKBENCH"   # la scène elle-même n'est pas utile : seul le compositeur compte
    sc.render.image_settings.file_format = "HDR"
    bpy.ops.render.render()
    bpy.data.images["Render Result"].save_render(str(chemin))
    sc.render.engine = moteur



LUMIERE = not DEHORS and not os.environ.get("SANS_LUMIERE")
if not LUMIERE:   # intérieurs : l'occlusion est comprise dans la lumière précalculée (plus bas)
    img = bpy.data.images.new(f"ao_{NOM}", ATLAS, ATLAS, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    cuire(bake, img)
    img.filepath_raw = str(PROC / f"ao_{NOM}.png")
    img.file_format = "PNG"
    img.save()
    print(f"occlusion de {NOM} : {time.time() - t0:.0f} s")

def cuire_rebonds():
    """Extérieur : lumière renvoyée seule (soleil et ciel réfléchis par le sol, les murs, les toits), sans
    l'éclairage direct, que la visite calcule en direct avec les ombres du soleil. Les murs à l'ombre
    prennent la teinte chaude de la pierre et du gravier en face, le bas des murs le vert de la pelouse."""
    ciel = json.loads((ROOT / "public/assets/textures/textures.json").read_text())["ciel_ete"]
    el, az = (0.5 - ciel["soleil_v"]) * math.pi, math.radians(215)
    w = sc.world
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.86, 0.91, 1.0, 1)
    bg.inputs["Strength"].default_value = 1.0
    out = next(n for n in w.node_tree.nodes if n.type == "OUTPUT_WORLD")
    w.node_tree.links.new(bg.outputs[0], out.inputs[0])
    sun = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
    sun.data.energy = 5.0
    sun.data.angle = math.radians(1.0)
    sun.data.color = (1.0, 0.95, 0.88)
    sun.rotation_euler = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))).to_track_quat("Z", "Y").to_euler()
    sc.collection.objects.link(sun)
    # le terrain autour du château : pelouse et gravier mêlés (couleur moyenne)
    terre = bpy.data.materials.new("sol_rebond")
    terre.use_nodes = True
    terre.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.2, 0.24, 0.13, 1)
    sol.data.materials.append(terre)
    sc.world.light_settings.distance = 0.0
    sc.cycles.samples = LUM_ECH
    sc.cycles.max_bounces = 3
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 0
    sc.cycles.transmission_bounces = 0
    sc.cycles.sample_clamp_indirect = 4.0
    img = bpy.data.images.new("lum_batiments", LUM_PX, LUM_PX, alpha=False, float_buffer=True)
    cuire(bake, img, "INDIRECT")
    debruiter(img, PROC / "lum_batiments.hdr")
    bpy.data.objects.remove(sun)
    sol.data.materials.clear()
    sc.cycles.samples = 24
    sc.world.light_settings.distance = PORTEE
    print(f"rebonds de lumière : {LUM_ECH} échantillons, {time.time() - t0:.0f} s")


if DEHORS and not os.environ.get("SANS_REBONDS"):
    cuire_rebonds()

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

def cuire_lumiere():
    it = next(d for d in json.loads((ROOT / "public/assets/data/interieurs.json").read_text()) if d["id"] == ID_INT[NOM])
    ciel = json.loads((ROOT / "public/assets/textures/textures.json").read_text())["ciel_ete"]
    el, az = (0.5 - ciel["soleil_v"]) * math.pi, math.radians(215)
    # monde : ciel d'été diffus, légèrement bleuté
    w = sc.world
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.86, 0.91, 1.0, 1)
    bg.inputs["Strength"].default_value = 1.0
    out = next(n for n in w.node_tree.nodes if n.type == "OUTPUT_WORLD")
    w.node_tree.links.new(bg.outputs[0], out.inputs[0])
    # soleil (repère Blender : x est, y nord, z haut)
    d = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    sun = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
    sun.data.energy = 5.0
    sun.data.angle = math.radians(1.0)
    sun.data.color = (1.0, 0.95, 0.88)
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    sc.collection.objects.link(sun)
    # lampes et lustres : lumière chaude (puissance proportionnelle à l'intensité de la visite)
    for k, l in enumerate(it["lumieres"]):
        lp = bpy.data.objects.new(f"lampe{k}", bpy.data.lights.new(f"lampe{k}", "POINT"))
        lp.data.energy = l["intensite"] * 4 * math.pi * 2.0
        lp.data.shadow_soft_size = 0.12
        lp.data.color = (1.0, 0.79, 0.56)
        lp.location = (l["x"], -l["z"], l["y"])
        sc.collection.objects.link(lp)
    # fenêtres ouvertes (le panneau « jour » ne sert qu'à la visite) ; abat-jour, cristaux, ampoules sans ombre
    for ob in sc.objects:
        if ob.type != "MESH":
            continue
        if "jour" in ob.name and "abat" not in ob.name:
            ob.hide_render = True
        if any(k in ob.name for k in ("abat_jour", "cristal", "ampoule", "vitrail", "Chandelier")):
            ob.visible_shadow = False
    sc.cycles.samples = LUM_ECH
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 0
    sc.cycles.transmission_bounces = 0
    sc.cycles.sample_clamp_indirect = 8.0
    sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
    img = bpy.data.images.new(f"lum_{NOM}", LUM_PX, LUM_PX, alpha=False, float_buffer=True)
    cuire(bake, img, "DIFFUSE")
    debruiter(img, PROC / f"lum_{NOM}.hdr")
    print(f"lumière de {NOM} : {LUM_ECH} échantillons, {time.time() - t0:.0f} s")


if LUMIERE:
    cuire_lumiere()

# ---------------------------------------------------------------- ré-export (UVMap → TEXCOORD_0, lightmap → TEXCOORD_1)
for ob in objs + objs_cc0:
    if ob.data.uv_layers:
        ob.data.uv_layers.active = ob.data.uv_layers[0]
        ob.data.uv_layers[0].active_render = True
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.export_scene.gltf(filepath=str(ROOT / f"public/assets/models/{NOM}.glb"), export_format="GLB", export_apply=True,
                          export_yup=True, export_normals=True, export_materials="EXPORT", export_texcoords=True)
print("OK →", ROOT / f"public/assets/models/{NOM}.glb", f"({time.time() - t0:.0f} s)")
