# -*- coding: utf-8 -*-
"""原版 logo 生成图标：只把圆角最外那圈浅白描边换成纯红。

实测原图（256px）：圆角对角线最外 2px 是 (236,236,234)、(234,244,242) 这类接近
纯白的描边，第 3px 起才是纯红 (255,4,4)。所以问题不是"羽化"，是设计里就带了一条
白描边。

处理只做一件事：在形状边缘 3px 环带内，把偏白的像素换成纯红，alpha 保持原值
（这样抗锯齿还在，不会出现毛刺或色带）。音符在图形内部，不受影响。
"""
import base64
import io
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "logo.png"
RED = (255, 4, 4)      # 原图红底实测值
WHITE_MIN = 160        # min(r,g,b) 高于此值视为白描边
BAND = 3               # 环带宽度（px）

im = Image.open(SRC).convert("RGBA")
W, H = im.size

alpha = im.getchannel("A")
shape = alpha.point(lambda v: 255 if v > 60 else 0)
inner = shape.filter(ImageFilter.MinFilter(2 * BAND + 1))
ring = ImageChops.subtract(shape, inner)

px = im.load()
ring_px = ring.load()
fixed = 0
for y in range(H):
    for x in range(W):
        if not ring_px[x, y]:
            continue
        r, g, b, a = px[x, y]
        if a == 0:
            continue
        if min(r, g, b) > WHITE_MIN:          # 这就是那条白描边
            px[x, y] = (*RED, a)
            fixed += 1

im.save(SRC, optimize=True)
print(f"logo.png -> {im.size}, 白描边像素替换 {fixed} 个")

sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
im.save(ROOT / "assets" / "ncm-watch.ico", format="ICO", sizes=sizes)
print("ico sizes:", sizes)

buf = io.BytesIO()
im.resize((32, 32), Image.LANCZOS).save(buf, format="PNG", optimize=True)
(ROOT / "assets" / "icon32.b64").write_text(
    base64.b64encode(buf.getvalue()).decode("ascii"), encoding="ascii")
print("icon32.b64 bytes:", len(buf.getvalue()))
