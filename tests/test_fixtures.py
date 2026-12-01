# -*- coding: utf-8 -*-
"""Regression tests against real encrypted fixtures.

The samples come from libparakeet's fixture directory (MIT licensed). The
audio inside them was produced by the upstream author with ffmpeg from a
Pixabay royalty-free sound effect, so the files are safe to redistribute.

Every fixture here is a real encrypted file, not a synthetic one: the point
is to prove the decryptors work on what the music platforms actually hand
out, not just on bytes we made up ourselves.

Known gaps are listed in ``KNOWN_FAILURES`` with the reason, so a regression
shows up as a test failure while an unfinished feature stays visible instead
of silently passing.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

FIXTURES = ROOT / "samples" / "fixtures"

# (file, platform key) — these decrypt to a real audio stream.
SUPPORTED = [
    ("test.mg3d", "migu"),
    ("test_kgm_v2.kgm", "kugou"),
    ("test_kgm_v3.kgm", "kugou"),
    ("test_kgm_v4.kgm", "kugou"),
]

# The decryptor runs but the output is not audio: it decrypts to the right
# length with the wrong bytes. These are the dangerous ones — the tool
# reports success while handing the user garbage.
SILENT_FAILURES = {
    "test_qmc1.qmcogg": "QQ 音乐的密钥派生与 music-unlock 的实现不同（真实文件上解出乱码）",
    "test_qmc2_rc4_EncV2.mgg": "同上",
    "test_xmly.x2m": "喜马拉雅的乱序表/密钥与 music-unlock 的实现不同",
    "test_xmly.x3m": "同上",
}

# The decryptor refuses outright.
KNOWN_FAILURES = {
    "test.ncm": "libparakeet 的 ncm 变体密钥派生与 ncmdump 不同（AES padding 不匹配）",
    "test_kuwo.kwm": "libparakeet 的 kwm 容器结构与 music-unlock 的 kwm 不同",
    "test_qmc2_map.mgg": "qmc2 的密钥派生是另一套（tan(seed) 交错 TEA key + CBC），未移植",
    "test_qmc2_rc4.mgg": "同上，rc4 变体",
}


AUDIO_MAGIC = (b"OggS", b"fLaC", b"ID3", b"RIFF", b"\xff\xfb", b"\xff\xf3",
               b"\xff\xf2", b"\x00\x00\x00\x18ftyp", b"\x00\x00\x00\x20ftyp")


def _is_audio(data: bytes) -> bool:
    """True when the bytes start with a known audio container signature."""
    return any(data.startswith(magic) for magic in AUDIO_MAGIC)


def _kgm_v4_env() -> None:
    """Point the KGM v4 decryptor at the fixture key tables.

    The upstream test uses slot key 1 = "09AZ"; the tables themselves are
    filled with lorem ipsum, which is enough to derive the right key.
    """
    os.environ["KGM_V4_SLOT_TABLE"] = str(FIXTURES / "test_kgm_v4_slotkey_table.bin")
    os.environ["KGM_V4_FILE_TABLE"] = str(FIXTURES / "test_kgm_v4_filekey_table.bin")
    os.environ["KGM_V4_SLOT_KEYS"] = "1:3039415A"
    try:
        from music_unlock.formats import extra
        extra.reload_overrides()
    except Exception:
        pass


class FixtureTest(unittest.TestCase):
    """Decrypt every real fixture through the watcher and check the audio."""

    @classmethod
    def setUpClass(cls) -> None:
        if not FIXTURES.is_dir():
            raise unittest.SkipTest("samples/fixtures/ not present")
        _kgm_v4_env()

    def _decrypt(self, name: str, platform: str):
        import nowtune

        src = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, src, True)
        shutil.copy(FIXTURES / name, src / name)

        cfg = dict(nowtune.DEFAULT)
        cfg["platforms"] = {platform: {"watch_dir": str(src), "enabled": True}}
        cfg["stable_checks"] = 1
        cfg["delete_source"] = False
        watcher = nowtune.Watcher(cfg)
        watcher.scan_once()
        return [p for p in src.iterdir() if p.suffix != Path(name).suffix]

    def test_fixtures_decrypt(self):
        for name, platform in SUPPORTED:
            with self.subTest(sample=name):
                produced = self._decrypt(name, platform)
                self.assertEqual(len(produced), 1, f"{name} 没有产出文件")
                data = produced[0].read_bytes()
                self.assertGreater(len(data), 1000, f"{name} 产出过小")
                # The real check is the container magic. A decryptor that
                # returns garbage of the right length would otherwise pass.
                # (The vendored mutagen is a slim build without oggvorbis, so
                # it cannot parse these files — the magic check stands in.)
                self.assertTrue(
                    _is_audio(data),
                    f"{name} 解出来不是音频（前 16 字节 {data[:16].hex()}）")

    def test_known_failures_still_fail(self):
        """Guard the known gaps so they cannot regress silently."""
        for name, reason in KNOWN_FAILURES.items():
            with self.subTest(sample=name):
                produced = self._decrypt(name, {
                    "test.ncm": "netease", "test_kuwo.kwm": "kuwo",
                }.get(name, "qq"))
                self.assertEqual(produced, [], f"{name} 突然能解了？{reason}")

    def test_silent_failures_stay_silent(self):
        """These decrypt to garbage today.

        If one starts producing real audio the gap is closed — the test then
        fails and the entry has to move over to SUPPORTED.
        """
        for name, reason in SILENT_FAILURES.items():
            with self.subTest(sample=name):
                produced = self._decrypt(name, {
                    "test_xmly.x2m": "ximalaya", "test_xmly.x3m": "ximalaya",
                }.get(name, "qq"))
                self.assertEqual(len(produced), 1, f"{name} 行为变了？{reason}")
                data = produced[0].read_bytes()
                self.assertFalse(
                    _is_audio(data),
                    f"{name} 现在能解出真音频了——把它挪进 SUPPORTED 列表")


if __name__ == "__main__":
    unittest.main()
