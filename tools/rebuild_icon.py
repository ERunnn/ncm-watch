# -*- coding: utf-8 -*-
"""Rebuild the app icon: strip the semi-transparent feather ring (it shows as a
white halo on dark backgrounds), then regenerate logo.png / .ico / icon32.b64."""
import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "logo.png"

im = Image.open(SRC).convert("RGBA")
W, H = im.size
px = im.load()

# 1) kill the feathered ring: anything below the threshold becomes transparent,
#    everything above becomes fully opaque so no halo is left when composited
#    on a dark background.
CUT = 200
for y in range(H):
    for x in range(W):
        r, g, b, a = px[x, y]
        if a < CUT:
            px[x, y] = (0, 0, 0, 0)
        elif a < 255:
            px[x, y] = (r, g, b, 255)

# 2) crop to the opaque content and re-centre on a square canvas with a small
#    breathing margin (4%), so the rounded corners never touch the edge.
alpha = im.getchannel("A")
bbox = alpha.getbbox()
if bbox:
    im = im.crop(bbox)

side = max(im.size)
margin = round(side * 0.04)
canvas_side = side + margin * 2
canvas = Image.new("RGBA", (canvas_side, canvas_side), (0, 0, 0, 0))
canvas.paste(im, ((canvas_side - im.width) // 2, (canvas_side - im.height) // 2), im)

# 3) downscale to 256 with a light unsharp so small sizes stay crisp
base = canvas.resize((256, 256), Image.LANCZOS)
base.save(SRC, optimize=True)
print("logo.png ->", base.size)

# 4) multi-size ico (PIL writes every requested size)
sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
base.save(ROOT / "assets" / "ncm-watch.ico", format="ICO", sizes=sizes)
print("ico sizes:", sizes)

# 5) refresh the 32px title-bar bitmap (base64 PNG used by the Tk window)
buf = io.BytesIO()
base.resize((32, 32), Image.LANCZOS).save(buf, format="PNG", optimize=True)
(ROOT / "assets" / "icon32.b64").write_text(
    base64.b64encode(buf.getvalue()).decode("ascii"), encoding="ascii")
print("icon32.b64 bytes:", len(buf.getvalue()))
