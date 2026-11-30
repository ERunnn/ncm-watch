# -*- coding: utf-8 -*-
"""把图标轮廓整体内缩 2px——纯"裁"，形状完全保真。

原图圆角最外 2px 是接近纯白的描边。颜色阈值/连通域的各种尝试都会在圆角上留下
毛刺或缺口（上一版把右下圆角误吃成了直角）。最稳的做法是直接对 alpha 做一次
「圆形灰度侵蚀」：每个像素取半径 2 圆盘内最小的 alpha。轮廓均匀收缩 3px（白边
被削掉），圆角仍是圆弧，抗锯齿过渡也保留（取最小值不会产生硬边）。

只改 alpha，RGB（红底、渐变、音符、盾牌）一个像素都不动。
"""
import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "logo.png"

im = Image.open(SRC).convert("RGBA")
W, H = im.size
alpha = im.getchannel("A")
ap = alpha.load()

R = 3
offsets = [(dx, dy) for dx in range(-R, R + 1) for dy in range(-R, R + 1)
           if dx * dx + dy * dy <= R * R]

out = Image.new("L", (W, H), 0)
op = out.load()
for y in range(H):
    for x in range(W):
        m = 255
        for dx, dy in offsets:
            nx, ny = x + dx, y + dy
            v = ap[nx, ny] if (0 <= nx < W and 0 <= ny < H) else 0
            if v < m:
                m = v
                if m == 0:
                    break
        op[x, y] = m

im.putalpha(out)
im.save(SRC, optimize=True)
print("logo.png ->", im.size)

sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
im.save(ROOT / "assets" / "ncm-watch.ico", format="ICO", sizes=sizes)
print("ico sizes:", sizes)

buf = io.BytesIO()
im.resize((32, 32), Image.LANCZOS).save(buf, format="PNG", optimize=True)
(ROOT / "assets" / "icon32.b64").write_text(
    base64.b64encode(buf.getvalue()).decode("ascii"), encoding="ascii")
print("icon32.b64 bytes:", len(buf.getvalue()))
