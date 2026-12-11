"""Build the sheet-metal drawer box + save SLDPRT/STEP/BMP + PNG preview.

Run from the repository root after `pip install -e .`:
    python examples/make_drawer.py
"""
import math, os, sys
from cli_anything.solidworks.utils.sw_backend import SolidWorksSession, call

HERE = os.path.dirname(os.path.abspath(__file__))
s = SolidWorksSession()
model = s.new_document("part")
title = call(model, "GetTitle")
print("NEW", title)

P = dict(length_mm=300.0, width_mm=200.0, wall_mm=100.0, front_mm=150.0,
         thickness_mm=1.5, radius_mm=1.5)
info = s.sheet_metal_drawer(model, **P)
print("features", info["features"])
print("volume     ", info["volume_mm3"])
print("expected   ", info["expected_volume_mm3"])
print("diff       ", info["volume_diff_mm3"])
print("bbox size  ", info["bbox_mm"]["size_mm"])
print("outer X    ", info["bbox_mm"]["size_mm"][0], "expect", P["length_mm"] + 2 * (P["radius_mm"] + P["thickness_mm"]))
print("outer Z    ", info["bbox_mm"]["size_mm"][2], "expect", P["width_mm"] + 2 * (P["radius_mm"] + P["thickness_mm"]))
print("height Y   ", info["bbox_mm"]["size_mm"][1], "expect", P["front_mm"] + P["thickness_mm"])

# ---- save + exports --------------------------------------------------
sldprt = os.path.join(HERE, "drawer.SLDPRT")
step = os.path.join(HERE, "drawer.STEP")
bmp = os.path.join(HERE, "drawer.bmp")
s.save_as(model, sldprt)
print("saved", sldprt, os.path.getsize(sldprt))
# STEP needs its own SaveAs3 on the same model (extension-based format)
r = model.SaveAs3(step, 0, 1)
print("STEP saveas code", r, os.path.getsize(step) if os.path.isfile(step) else "missing")
ok = s.save_bmp(model, bmp)
print("bmp ok", ok, os.path.getsize(bmp) if os.path.isfile(bmp) else "missing")
with open(bmp, "rb") as fh:
    print("bmp sig", fh.read(2))

from PIL import Image
png = os.path.join(HERE, "drawer_preview.png")
Image.open(bmp).save(png)
print("png", png, os.path.getsize(png))

print("TITLE", title, "SLDPRT", sldprt)
