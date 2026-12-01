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
    ("test_qmc2_map.mgg", "qq"),
    ("test_qmc2_rc4.mgg", "qq"),
    ("test_qmc2_rc4_EncV2.mgg", "qq"),
    ("test_qmc1.qmcogg", "qq"),
    ("test_xmly.x2m", "ximalaya"),
    ("test_xmly.x3m", "ximalaya"),
    ("test.ncm", "netease"),
    ("test_kuwo.kwm", "kuwo"),
]

# The upstream fixtures were encrypted with libparakeet's own test keys. They
# are not embedded in the files, so pass them the same way the upstream tests
# do. Real downloads keep using music-unlock's built-in keys; these env vars
# only enable the alternate algorithm for verification.
FIXTURE_KEYS = {
    "X2M_SCRAMBLE": (FIXTURES / "xmly_scramble_table.txt").read_text("utf-8"),
    "X3M_SCRAMBLE": (FIXTURES / "xmly_scramble_table.txt").read_text("utf-8"),
    "QMC1_KEY": (
        "FF01020304050607FE08090A0B0C0D0E"
        "FF0F101112131415FE161718191A1B1C"
        "FF1D1E1F20212223FE2425262728292A"
        "FF2B2C2D2E2F3031FE32333435363738"
        "FF38373635343332FE31302F2E2D2C2B"
        "FF2A292827262524FE232221201F1E1D"
        "FF1C1B1A19181716FE1514131211100F"
        "FF0E0D0C0B0A0908FE07060504030201"
    ),
    "NCM_CORE_KEY": "80886A09092E287FB166B38D0CEBC71A",
    "KWM_V1_KEY": "7C3133F13774703E2539282DE9C8B3C3DF6D29B3B2A40BFF3E0F607AE678EE33",
    "X2M_KEY": "9A5AD506",
    "X3M_KEY": "590206D9CAACD2D373CDBC1AB5979AC457AB4E2113F37C7A26A5AC8BFC50FE97",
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
        cls._old_env = {key: os.environ.get(key) for key in FIXTURE_KEYS}
        _kgm_v4_env()
        for key, value in FIXTURE_KEYS.items():
            os.environ[key] = value
        from music_unlock.formats import extra
        extra.reload_overrides()

    @classmethod
    def tearDownClass(cls) -> None:
        for key, value in cls._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        from music_unlock.formats import extra
        extra.reload_overrides()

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

    def test_all_fixtures_are_covered(self):
        """Every fixture in the folder must have a supported expectation."""
        covered = {name for name, _ in SUPPORTED}
        for path in FIXTURES.iterdir():
            if path.suffix in (".bin", ".md", ".txt"):
                continue  # key table / documentation, not an encrypted song
            self.assertIn(path.name, covered,
                          f"{path.name} 没有回归测试期望")


if __name__ == "__main__":
    unittest.main()
