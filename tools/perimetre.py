#!/usr/bin/env python3
"""Capture annotée du périmètre : château (U autour de la cour) vs ferme (décor)."""
import json, sys
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import shape
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from common import *

ortho = Image.fromarray(mosaic("ortho", "jpg"))
res = CFG["ortho_resolution_m"]
groups = json.loads((ROOT / "tools/perimetre.json").read_text())
d = ImageDraw.Draw(ortho)
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34) if pathlib.Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf").exists() else None
for f in features("bdtopo_batiment.json"):
    cid = f["properties"]["cleabs"]
    g = shape(f["geometry"])
    c = g.centroid
    if abs(c.x - OX) > 260 or abs(c.y - OY) > 200:
        continue
    col = (255, 60, 60) if cid in groups["chateau"] else (80, 160, 255)
    for poly in getattr(g, "geoms", [g]):
        d.line([to_px(x, y, res) for x, y, *_ in poly.exterior.coords], fill=col, width=5)
for txt, (x, y), col in groups["labels"]:
    px, py = to_px(OX + x, OY + y, res)
    d.text((px, py), txt, fill=tuple(col), font=font, stroke_width=3, stroke_fill=(0, 0, 0))
cx, cy = to_px(OX, OY, res)
crop = ortho.crop((int(cx - 1000), int(cy - 700), int(cx + 1500), int(cy + 900)))
crop.save(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs/captures/00_perimetre.jpg", quality=88)
