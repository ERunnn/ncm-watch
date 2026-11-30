# -*- coding: utf-8 -*-
"""Build a syntactically valid .ncm fixture for tests (contains no real music)."""
from __future__ import annotations

import base64
import io
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "compat"))
sys.path.insert(0, str(ROOT / "vendor"))

from Crypto.Cipher import AES  # noqa: E402
from Crypto.Util.Padding import pad  # noqa: E402
from PIL import Image  # noqa: E402

from ncmdump.core import NeteaseCloudMusicFile as NCM  # noqa: E402
from ncmdump.crypto import NCMRC4  # noqa: E402

MUSIC_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x64" + b"FAKE-AUDIO-DATA" * 8


def make_wav_bytes(seconds: float = 0.4, sample_rate: int = 44100) -> bytes:
    """A genuinely decodable PCM WAV (sine sweep), for transcode tests."""
    import math
    frames = int(sample_rate * seconds)
    data = bytearray()
    for i in range(frames):
        v = int(11000 * math.sin(2 * math.pi * 440 * i / sample_rate))
        data += struct.pack("<hh", v, v)
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 2, sample_rate,
                                    sample_rate * 4, 4, 16)
    header += b"data" + struct.pack("<I", len(data))
    return header + bytes(data)


def aes_ecb_encrypt(key: bytes, data: bytes) -> bytes:
    return AES.new(key, AES.MODE_ECB).encrypt(pad(data, 16))


def build_sample(path: Path, fmt: str = "mp3", music_bytes: bytes | None = None) -> Path:
    meta = {
        "format": fmt,
        "musicId": 123456,
        "musicName": "测试曲目",
        "artist": [["测试艺人", 1]],
        "album": "测试专辑",
        "albumPic": "http://127.0.0.1:1/unreachable.jpg",  # must stay offline-safe: cover is embedded below
    }
    # Real ncm metadata plaintext is prefixed with the metadata type, e.g. "music:{...}".
    json_bytes = b"music:" + json.dumps(meta, ensure_ascii=False).encode("utf-8")
    metadata_enc = b"163 key(Don't modify):" + base64.b64encode(
        aes_ecb_encrypt(NCM.AES_KEY_METADATA, json_bytes)
    )
    metadata_enc = bytes(b ^ NCM.METADATA_XORBYTE for b in metadata_enc)

    rc4_key = b"0123456789abcdef"
    rc4_enc = bytes(
        b ^ NCM.RC4_KEY_XORBYTE
        for b in aes_ecb_encrypt(NCM.AES_KEY_RC4_KEY, b"neteasecloudmusic" + rc4_key)
    )

    buf = io.BytesIO()
    Image.new("RGB", (2, 2), (200, 100, 50)).save(buf, format="JPEG")
    cover = buf.getvalue()

    music_enc = NCMRC4(rc4_key).decrypt(music_bytes if music_bytes is not None else MUSIC_BYTES)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(NCM.MAGIC_HEADER)
        f.write(b"\x01\x00")
        f.write(struct.pack("<I", len(rc4_enc)))
        f.write(rc4_enc)
        f.write(struct.pack("<I", len(metadata_enc)))
        f.write(metadata_enc)
        f.write(struct.pack("<I", 0))
        f.write(b"\x00" * 5)
        f.write(struct.pack("<I", len(cover)))
        f.write(cover)
        f.write(music_enc)
    return path


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    print(build_sample(target / "测试曲目.ncm"))
