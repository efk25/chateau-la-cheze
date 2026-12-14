#!/usr/bin/env python3
"""Télécharge les données ouvertes IGN (Géoplateforme) autour du château.

- LiDAR HD : MNT (sol) et MNS (sursol) à 50 cm, via WMS-R en float32 brut
- BD ORTHO : orthophoto 20 cm
- BD TOPO  : bâtiments, routes/chemins, surfaces d'eau (WFS, GeoJSON)

Sortie : data/raw/ (non versionné, se régénère avec ce script).
Usage  : python3 tools/fetch_ign.py
"""
import json, pathlib, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "tools/config.json").read_text())
RAW = ROOT / "data/raw"
RAW.mkdir(parents=True, exist_ok=True)

OX, OY = CFG["origin_l93"]
H = CFG["terrain_half_size_m"]
BBOX = (OX - H, OY - H, OX + H, OY + H)
WMS = "https://data.geopf.fr/wms-r"
WFS = "https://data.geopf.fr/wfs/ows"
TILE = 2000  # px max par requête


def get(url, dest, tries=6):
    print("→", dest.name)
    for t in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                dest.write_bytes(r.read())
            return
        except Exception as e:  # le service IGN renvoie parfois 503
            print("   nouvelle tentative", t + 1, e)
            time.sleep(5 * (t + 1))
    raise RuntimeError("échec " + dest.name)


def wms(layer, bbox, w, h, fmt):
    q = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap", LAYERS=layer, STYLES="",
             CRS="EPSG:2154", BBOX=",".join(map(str, bbox)), WIDTH=w, HEIGHT=h, FORMAT=fmt)
    return WMS + "?" + urllib.parse.urlencode(q)


def tiled(layer, res, fmt, name, ext):
    """Découpe la bbox en tuiles <= TILE px ; écrit name_i_j.ext (i = colonne, j = ligne depuis le nord)."""
    size = BBOX[2] - BBOX[0]
    n = int(round(size / res))
    k = -(-n // TILE)
    step = size / k
    px = int(round(step / res))
    for j in range(k):
        for i in range(k):
            x0 = BBOX[0] + i * step
            y1 = BBOX[3] - j * step
            dest = RAW / f"{name}_{i}_{j}.{ext}"
            if not dest.exists():
                get(wms(layer, (x0, y1 - step, x0 + step, y1), px, px, fmt), dest)
    (RAW / f"{name}.json").write_text(json.dumps({"tiles": k, "px": px, "bbox": BBOX}))


def wfs(typename, dest):
    q = dict(SERVICE="WFS", VERSION="2.0.0", REQUEST="GetFeature", TYPENAMES=typename,
             SRSNAME="EPSG:2154", BBOX=",".join(map(str, BBOX)) + ",EPSG:2154",
             OUTPUTFORMAT="application/json", COUNT=5000)
    if not dest.exists():
        get(WFS + "?" + urllib.parse.urlencode(q), dest)


if __name__ == "__main__":
    tiled("IGNF_LIDAR-HD_MNT_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93", CFG["dem_resolution_m"], "image/x-bil;bits=32", "mnt", "bil")
    tiled("IGNF_LIDAR-HD_MNS_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93", CFG["dem_resolution_m"], "image/x-bil;bits=32", "mns", "bil")
    tiled("HR.ORTHOIMAGERY.ORTHOPHOTOS", CFG["ortho_resolution_m"], "image/jpeg", "ortho", "jpg")
    wfs("BDTOPO_V3:batiment", RAW / "bdtopo_batiment.json")
    wfs("BDTOPO_V3:troncon_de_route", RAW / "bdtopo_routes.json")
    wfs("BDTOPO_V3:surface_hydrographique", RAW / "bdtopo_eau.json")
    print("OK")
