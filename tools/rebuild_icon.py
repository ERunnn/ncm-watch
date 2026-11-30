# -*- coding: utf-8 -*-
"""裁掉圆角那圈白描边（设为透明），不是给它改颜色。

原图圆角最外 2px 是 (236,236,234) 这类接近纯白的描边。做法很直接：
在形状边缘的环带里，凡是偏白的像素一律变透明——等于沿轮廓把这圈白"剪"掉，
剩下的红块边缘就是纯红。不涂色、不重绘、不缩放，形状随原始 alpha 自然内缩。
"""
import base64
import io
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "logo.png"
WHITE_MIN = 150      # min(r,g,b) 高于此值算白描边
BAND = 4             # 只处理形状边缘 4px 以内的像素（音符在内部，不受影响）

im = Image.open(SRC).convert("RGBA")
W, H = im.size

alpha = im.getchannel("A")
shape = alpha.point(lambda v: 255 if v > 40 else 0)
inner = shape.filter(ImageFilter.MinFilter(2 * BAND + 1))
ring = ImageChops.subtract(shape, inner)

px = im.load()
ring_px = ring.load()
cut = 0
for y in range(H):
    for x in range(W):
        if not ring_px[x, y]:
            continue
        r, g, b, a = px[x, y]
        if a and min(r, g, b) > WHITE_MIN:
            px[x, y] = (0, 0, 0, 0)     # 裁掉
            cut += 1

im.save(SRC, optimize=True)
print(f"logo.png -> {im.size}, 裁掉白边像素 {cut} 个")

sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
im.save(ROOT / "assets" / "ncm-watch.ico", format="ICO", sizes=sizes)
print("ico sizes:", sizes)

buf = io.BytesIO()
im.resize((32, 32), Image.LANCZOS).save(buf, format="PNG", optimize=True)
(ROOT / "assets" / "icon32.b64").write_text(
    base64.b64encode(buf.getvalue()).decode("ascii"), encoding="ascii")
print("icon32.b64 bytes:", len(buf.getvalue()))
