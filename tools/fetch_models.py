"""Meubles 3D libres de droits (CC0, Poly Haven) : téléchargement des glTF 1K dans data/raw/models/<id>/.
Usage : python3 tools/fetch_models.py      (auteurs : docs/CREDITS.md)
Utilisés par tools/blender/build_logis.py à la place des meubles simplifiés de même usage."""
import json, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODELES = ["ArmChair_01", "GreenChair_01", "Sofa_01", "Chandelier_03", "round_wooden_table_01",
           "GothicCabinet_01", "GothicCommode_01", "marble_bust_01"]


def ouvre(url):   # l'API refuse l'agent par défaut de Python : on se présente sous un nom générique
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "visite-3d/1.0"}))


def get(url, dest):
    if dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with ouvre(url) as r:
        dest.write_bytes(r.read())


for mid in MODELES:
    d = ROOT / "data/raw/models" / mid
    with ouvre(f"https://api.polyhaven.com/files/{mid}") as r:
        g = json.load(r)["gltf"]["1k"]["gltf"]
    get(g["url"], d / f"{mid}.gltf")
    for rel, f in g["include"].items():
        get(f["url"], d / rel)
    print(mid, "OK")
