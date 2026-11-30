# -*- coding: utf-8 -*-
"""Minimal imghdr shim for Python 3.13+ (stdlib imghdr removed in 3.13).

Only implements what() with the signatures used by ncmdump-py:
    imghdr.what(None, header_bytes) -> str | None
"""


def what(file, h=None):
    if h is None:
        if hasattr(file, "read"):
            h = file.read(32)
        else:
            with open(file, "rb") as f:
                h = f.read(32)

    if not h:
        return None
    if h[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if h[:2] == b"BM":
        return "bmp"
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return "webp"
    if h[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    return None
