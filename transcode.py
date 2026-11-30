# -*- coding: utf-8 -*-
"""Real transcoding for ncm-watch.

Decode via libsndfile (ctypes binding to lib/libsndfile_x64.dll, no numpy),
encode via lameenc for MP3; libsndfile itself writes FLAC/WAV/OGG.
Tags and cover art are carried over with mutagen afterwards.
"""
from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path

LOG = logging.getLogger("ncm-watch")

FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    _LIB_DIR = Path(sys._MEIPASS) / "lib"          # type: ignore[attr-defined]
else:
    _LIB_DIR = Path(__file__).resolve().parent / "lib"

DLL_NAME = "libsndfile_x64.dll"

# libsndfile public format constants (stable ABI)
SFM_READ = 0x10
SFM_WRITE = 0x20
SF_FORMAT_WAV = 0x010000
SF_FORMAT_FLAC = 0x170000
SF_FORMAT_OGG = 0x200000
SF_FORMAT_PCM_16 = 0x0002
SF_FORMAT_VORBIS = 0x0060

TARGET_FORMATS = {
    "flac": SF_FORMAT_FLAC | SF_FORMAT_PCM_16,
    "wav": SF_FORMAT_WAV | SF_FORMAT_PCM_16,
    "ogg": SF_FORMAT_OGG | SF_FORMAT_VORBIS,
}

TRANSCODE_SOURCES = ("mp3", "flac", "wav", "ogg")   # libsndfile can decode these
TRANSCODE_TARGETS = ("mp3", "flac", "wav", "ogg")

# Sources that libsndfile cannot even decode (keep original instead).
UNDECODABLE = ("m4a", "aac", "ape", "wma")

_CHUNK_FRAMES = 65536

_lib = None


class SF_INFO(ctypes.Structure):
    _fields_ = [
        ("frames", ctypes.c_int64),
        ("samplerate", ctypes.c_int32),
        ("channels", ctypes.c_int32),
        ("format", ctypes.c_int32),
        ("sections", ctypes.c_int32),
        ("seekable", ctypes.c_int32),
    ]


def _load_libsndfile():
    global _lib
    if _lib is not None:
        return _lib
    dll = _LIB_DIR / DLL_NAME
    lib = ctypes.CDLL(str(dll))
    lib.sf_open.restype = ctypes.c_void_p
    lib.sf_open.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(SF_INFO)]
    lib.sf_readf_short.restype = ctypes.c_int64
    lib.sf_readf_short.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_int64]
    lib.sf_writef_short.restype = ctypes.c_int64
    lib.sf_writef_short.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_int64]
    lib.sf_close.restype = ctypes.c_int
    lib.sf_close.argtypes = [ctypes.c_void_p]
    lib.sf_strerror.restype = ctypes.c_char_p
    lib.sf_strerror.argtypes = [ctypes.c_void_p]
    _lib = lib
    return lib


def _sf_err(lib, handle) -> str:
    msg = lib.sf_strerror(handle)
    return msg.decode("utf-8", "replace") if msg else "unknown libsndfile error"


def _decode_chunks(lib, sf, channels: int):
    """Yield interleaved int16 byte chunks from an open libsndfile handle."""
    buf = (ctypes.c_int16 * (_CHUNK_FRAMES * channels))()
    view = memoryview(buf).cast("B")
    stride = channels * 2
    while True:
        n = lib.sf_readf_short(sf, buf, _CHUNK_FRAMES)
        if n <= 0:
            break
        yield bytes(view[: n * stride])


def _encode_mp3(lib, sf, info: SF_INFO, dst: Path) -> None:
    import lameenc

    if info.channels not in (1, 2):
        raise RuntimeError(f"mp3 encoder supports 1-2 channels, source has {info.channels}")
    enc = lameenc.Encoder()
    enc.set_bit_rate(320)
    enc.set_in_sample_rate(info.samplerate)
    enc.set_channels(info.channels)
    enc.set_quality(2)
    enc.silence()

    out = bytearray()
    for chunk in _decode_chunks(lib, sf, info.channels):
        out.extend(enc.encode(chunk))
    out.extend(enc.flush())
    if not out:
        raise RuntimeError("mp3 encoder produced no data")
    dst.write_bytes(bytes(out))


def _write_with_libsndfile(lib, sf, info: SF_INFO, dst: Path, target: str) -> None:
    out_info = SF_INFO()
    out_info.samplerate = info.samplerate
    out_info.channels = info.channels
    out_info.format = TARGET_FORMATS[target]
    out = lib.sf_open(str(dst).encode("utf-8"), SFM_WRITE, ctypes.byref(out_info))
    if not out:
        raise RuntimeError(f"cannot open {dst.name} for writing: {_sf_err(lib, None)}")
    try:
        for chunk in _decode_chunks(lib, sf, info.channels):
            n = len(chunk) // (info.channels * 2)
            buf = (ctypes.c_int16 * (n * info.channels)).from_buffer_copy(chunk)
            written = lib.sf_writef_short(out, buf, n)
            if written != n:
                raise RuntimeError(f"short write to {dst.name}: {_sf_err(lib, out)}")
    finally:
        lib.sf_close(out)


def can_transcode(source_fmt: str, target_fmt: str) -> bool:
    return source_fmt in TRANSCODE_SOURCES and target_fmt in TRANSCODE_TARGETS


def transcode(src: Path, dst: Path, target: str) -> None:
    """Re-encode an audio file into `target` (mp3/flac/wav/ogg). Raises on failure."""
    if target == "mp3":
        import lameenc  # noqa: F401  (fail fast if missing)
    lib = _load_libsndfile()
    info = SF_INFO()
    sf = lib.sf_open(str(src).encode("utf-8"), SFM_READ, ctypes.byref(info))
    if not sf:
        raise RuntimeError(f"cannot decode {src.name}: {_sf_err(lib, None)}")
    try:
        if info.samplerate <= 0 or info.channels <= 0:
            raise RuntimeError(f"invalid stream info in {src.name}")
        if target == "mp3":
            _encode_mp3(lib, sf, info, dst)
        else:
            _write_with_libsndfile(lib, sf, info, dst, target)
    finally:
        lib.sf_close(sf)


def copy_metadata(src: Path, dst: Path) -> None:
    """Carry basic tags and the cover art from the decrypted file to the
    transcoded one. Failures are logged but never fatal."""
    try:
        from mutagen.flac import FLAC, Picture
        from mutagen.id3 import APIC, ID3, ID3NoHeaderError
        from mutagen.id3 import PictureType, TALB, TCON, TDRC, TIT2, TPE1, TRCK

        tag_ids = (
            ("TIT2", "title"), ("TPE1", "artist"), ("TALB", "album"),
            ("TDRC", "date"), ("TCON", "genre"), ("TRCK", "tracknumber"),
        )
        tags: dict[str, list[str]] = {}
        cover: tuple[bytes, str] | None = None

        src_fmt = src.suffix.lower().lstrip(".")
        if src_fmt == "flac":
            f = FLAC(src)
            for _, key in tag_ids:
                if key in f.tags:
                    tags[key] = list(f.tags[key])
            if f.pictures:
                cover = (f.pictures[0].data, f.pictures[0].mime)
        elif src_fmt == "mp3":
            try:
                id3 = ID3(src)
            except ID3NoHeaderError:
                id3 = None
            if id3 is not None:
                for fid, key in tag_ids:
                    frames = id3.getall(fid)
                    if frames:
                        tags[key] = [str(x) for x in frames]
                pics = id3.getall("APIC")
                if pics:
                    cover = (pics[0].data, pics[0].mime or "image/jpeg")
        elif src_fmt == "ogg":
            from mutagen.oggvorbis import OggVorbis
            ov = OggVorbis(src)
            for _, key in tag_ids:
                if ov.get(key):
                    tags[key] = list(ov.get(key))
        else:
            return

        dst_fmt = dst.suffix.lower().lstrip(".")
        if dst_fmt == "mp3":
            id3 = ID3()
            if tags.get("title"):
                id3.add(TIT2(encoding=3, text=tags["title"]))
            if tags.get("artist"):
                id3.add(TPE1(encoding=3, text=tags["artist"]))
            if tags.get("album"):
                id3.add(TALB(encoding=3, text=tags["album"]))
            if tags.get("date"):
                id3.add(TDRC(encoding=3, text=tags["date"]))
            if tags.get("genre"):
                id3.add(TCON(encoding=3, text=tags["genre"]))
            if tags.get("tracknumber"):
                id3.add(TRCK(encoding=3, text=tags["tracknumber"]))
            if cover:
                id3.add(APIC(encoding=3, mime=cover[1], type=PictureType.COVER_FRONT,
                             desc="", data=cover[0]))
            id3.save(dst)
        elif dst_fmt == "flac":
            f = FLAC(dst)
            for key, values in tags.items():
                if values:
                    f[key] = values
            if cover:
                pic = Picture()
                pic.data = cover[0]
                pic.mime = cover[1]
                pic.type = PictureType.COVER_FRONT
                f.add_picture(pic)
            f.save()
        elif dst_fmt == "ogg":
            from mutagen.oggvorbis import OggVorbis
            ov = OggVorbis(dst)
            for key, values in tags.items():
                if values:
                    ov[key] = values
            ov.save()
    except Exception as exc:
        LOG.warning("搬运标签/封面失败（不影响音频）: %s", exc)
