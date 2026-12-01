# -*- coding: utf-8 -*-
"""End-to-end checks for the watcher, using a real (synthetic) .ncm fixture."""
from __future__ import annotations

import json
import ctypes
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ncm_watch  # noqa: E402
from make_sample_ncm import MUSIC_BYTES, build_sample, make_wav_bytes  # noqa: E402

try:
    import lameenc  # noqa: F401
    HAS_LAMEENC = True
except ImportError:
    HAS_LAMEENC = False  # vendor ships the cp312 wheel; other interpreters skip


class WatcherTest(unittest.TestCase):
    def test_python313_imghdr_shim(self):
        import imghdr
        self.assertEqual(imghdr.what(None, b"\xff\xd8\xff\xe0"), "jpeg")
        self.assertEqual(imghdr.what(None, b"\x89PNG\r\n\x1a\nxxxx"), "png")
        self.assertIsNone(imghdr.what(None, b"not an image"))

    def test_waits_two_scans_then_converts_and_deletes_source(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            ncm = build_sample(src / "song.ncm")
            out = src / "out"
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(out), stable_checks=2, delete_source=True)
            watcher = ncm_watch.Watcher(cfg)

            watcher.scan_once()  # first sighting: only record size+mtime
            self.assertEqual(list(out.glob("*.mp3")), [])
            self.assertTrue(ncm.exists())

            watcher.scan_once()  # second sighting: stable, convert
            dumped = list(out.glob("*.mp3"))
            self.assertEqual(len(dumped), 1, "expected exactly one mp3")
            self.assertGreater(dumped[0].stat().st_size, 0)
            self.assertIn(MUSIC_BYTES[16:32], dumped[0].read_bytes())
            self.assertFalse(ncm.exists(), "delete_source should remove the .ncm")
            self.assertEqual((watcher.converted, watcher.failed), (1, 0))

            watcher.scan_once()  # must not reprocess deleted source
            self.assertEqual(watcher.converted, 1)

    def test_empty_placeholder_is_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            (src / "empty.ncm").write_bytes(b"")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            watcher.scan_once()
            self.assertEqual((watcher.converted, watcher.failed), (0, 0))

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "song.ncm")
            out = src / "out"
            out.mkdir()
            (out / "song.mp3").write_bytes(b"already here")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(out), stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual((out / "song.mp3").read_bytes(), b"already here")
            self.assertEqual(watcher.converted, 0)

    def test_flac_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "lossless.ncm", fmt="flac")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual(len(list((src / "out").glob("*.flac"))), 1)
            self.assertEqual(watcher.failed, 0)

    def _make_real_flac(self, src: Path, name: str = "song.flac") -> Path:
        """Use our own transcoder to build a genuinely decodable FLAC."""
        import transcode
        wav = src / ".__raw__.wav"
        wav.write_bytes(make_wav_bytes())
        transcode.transcode(wav, src / name, "flac")
        wav.unlink()
        return src / name

    def _make_real_mp3(self, src: Path, name: str = "song.mp3") -> Path:
        import transcode
        wav = src / ".__raw__.wav"
        wav.write_bytes(make_wav_bytes())
        transcode.transcode(wav, src / name, "mp3")
        wav.unlink()
        return src / name

    def test_transcode_flac_to_mp3_keeps_tags_and_cover(self):
        if not HAS_LAMEENC:
            self.skipTest("lameenc wheel is cp312-only")
            return
        import transcode
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            real_flac = self._make_real_flac(src)
            build_sample(src / "song.ncm", fmt="flac",
                         music_bytes=real_flac.read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"),
                       stable_checks=1, output_format="mp3")
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()

            out = list((src / "out").glob("*.mp3"))
            self.assertEqual(len(out), 1, "must transcode flac -> mp3")
            self.assertFalse(list((src / "out").glob("*.__src__.*")),
                             "intermediate file must be removed")

            # audio stream must be decodable
            lib = transcode._load_libsndfile()
            info = transcode.SF_INFO()
            sf = lib.sf_open(str(out[0]).encode("utf-8"), transcode.SFM_READ,
                             ctypes.byref(info))
            self.assertTrue(sf)
            self.assertGreater(info.frames, 0)
            lib.sf_close(sf)

            # tags and cover must be carried over from the flac
            from mutagen.id3 import ID3
            id3 = ID3(out[0])
            self.assertIn("测试曲目", str(id3.getall("TIT2")[0]))
            self.assertIn("测试艺人", str(id3.getall("TPE1")[0]))
            self.assertTrue(id3.getall("APIC"), "cover must be carried over")
            self.assertEqual((watcher.converted, watcher.failed), (1, 0))

    def test_transcode_mp3_to_flac(self):
        if not HAS_LAMEENC:
            self.skipTest("lameenc wheel is cp312-only")
            return
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            real_mp3 = self._make_real_mp3(src)
            build_sample(src / "lossless.ncm", fmt="mp3",
                         music_bytes=real_mp3.read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"),
                       stable_checks=1, output_format="flac")
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()

            out = list((src / "out").glob("*.flac"))
            self.assertEqual(len(out), 1)
            self.assertEqual((watcher.converted, watcher.failed), (1, 0))

            from mutagen.flac import FLAC
            f = FLAC(out[0])
            self.assertGreater(f.info.length, 0.1)
            self.assertIn("测试曲目", f.get("title", [""])[0])

    def test_undecodable_source_keeps_original_format(self):
        """m4a/aac cannot be decoded by libsndfile: output in original format."""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "song.ncm", fmt="m4a")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"),
                       stable_checks=1, output_format="mp3")
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual(len(list((src / "out").glob("*.m4a"))), 1,
                             "undecodable source must be kept in original format")
            self.assertEqual(list((src / "out").glob("*.mp3")), [])
            self.assertEqual((watcher.converted, watcher.failed), (1, 0))

    def test_output_format_all_keeps_every_format(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "lossless.ncm", fmt="flac")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual(len(list((src / "out").glob("*.flac"))), 1)
            self.assertEqual(watcher.failed, 0)

    def test_config_hot_reload_changes_transcode_target(self):
        if not HAS_LAMEENC:
            self.skipTest("lameenc wheel is cp312-only")
            return
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            real_flac = self._make_real_flac(src, "audio.flac")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
            config = src / "config.json"
            config.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
            watcher = ncm_watch.Watcher(ncm_watch.load_config(config), config_path=config)

            # change the saved settings between two polls (second double-click)
            changed = dict(cfg)
            changed["output_format"] = "mp3"
            config.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
            # NTFS may keep the same mtime for writes within one tick; force it
            import os
            stamp = config.stat().st_mtime_ns + 10_000_000
            os.utime(config, ns=(stamp, stamp))
            self.assertTrue(watcher.reload_if_changed())
            self.assertEqual(watcher.cfg["output_format"], "mp3")

            build_sample(src / "song.ncm", fmt="flac",
                         music_bytes=real_flac.read_bytes())
            watcher.scan_once()
            self.assertEqual(len(list((src / "out").glob("*.mp3"))), 1,
                             "after reload, flac must be transcoded to mp3")
            self.assertFalse(watcher.reload_if_changed(), "unchanged mtime must not reload")

    def test_lyrics_copied_when_output_dir_differs(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "song.ncm")
            lyrics = "[00:01.00]第一句\n[00:05.50]第二句\n"
            (src / "song.lrc").write_text(lyrics, encoding="utf-8")
            out = src / "out"
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(out),
                       stable_checks=1, delete_source=True)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()

            self.assertFalse((src / "song.ncm").exists(), "ncm deleted by config")
            self.assertTrue((out / "song.mp3").exists())
            self.assertTrue((out / "song.lrc").exists(), "lyrics must follow the audio")
            self.assertEqual((out / "song.lrc").read_text("utf-8"), lyrics)
            self.assertTrue((src / "song.lrc").exists(), "source lyrics must be kept")

    def test_lyrics_not_copied_when_same_dir(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "song.ncm")
            (src / "song.lrc").write_text("[00:01.00]x\n", encoding="utf-8")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir="", stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual(len(list(src.glob("*.lrc"))), 1, "no duplicate lrc expected")

    def test_dotted_name_keeps_full_filename(self):
        """'feat.' in the file name must not be eaten as an extension."""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            name = "owtiss,angelicxmei - be urself (feat. angelicxmei)"
            build_sample(src / (name + ".ncm"))
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()

            out = src / "out"
            produced = sorted(p.name for p in out.iterdir())
            self.assertEqual(watcher.converted, 1)
            self.assertIn(name + ".mp3", produced, f"name was mangled: {produced}")
            self.assertFalse(any(p.startswith("_ncmwatch_staging") for p in produced),
                             "staging file must not survive")

    def test_dotted_name_transcode_keeps_full_filename(self):
        if not HAS_LAMEENC:
            self.skipTest("lameenc wheel is cp312-only")
            return
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            name = "Artist - Song (feat. Someone)"
            real_flac = self._make_real_flac(src)
            build_sample(src / (name + ".ncm"), fmt="flac",
                         music_bytes=real_flac.read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), output_dir=str(src / "out"),
                       stable_checks=1, output_format="mp3")
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            produced = sorted(p.name for p in (src / "out").iterdir())
            self.assertIn(name + ".mp3", produced, f"name was mangled: {produced}")

    def test_delete_source_confirm_logic(self):
        """Enabling 'delete .ncm' requires an acknowledged confirmation dialog."""
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest("tkinter unavailable")
            return
        from unittest.mock import patch
        import settings_gui

        root = tk.Tk()
        root.withdraw()
        try:
            var = tk.BooleanVar(value=True)
            with patch("settings_gui._modal", return_value=1) as mb:
                settings_gui.confirm_delete_ncm(var)
                self.assertEqual(mb.call_count, 1)
            self.assertFalse(var.get(), "declining must roll the checkbox back")

            var.set(True)
            with patch("settings_gui._modal", return_value=0):
                settings_gui.confirm_delete_ncm(var)
            self.assertTrue(var.get(), "accepting must keep the checkbox on")
        finally:
            root.destroy()

    def test_multi_platform_samples(self):
        """Official vectors for QMC / KGM must flow through the whole watcher."""
        samples = ROOT / "samples"
        if not samples.is_dir():
            self.skipTest("samples/ not present")
        cases = (
            ("qmc0_static_raw.bin", "qmc0", "qmc0_static_target.bin"),
            ("test_kugou_kgm.dat", "kgm", "test_kugou_kgm_right.dat"),
        )
        for raw_name, suffix, expected_name in cases:
            with self.subTest(format=suffix):
                with tempfile.TemporaryDirectory() as td:
                    src = Path(td)
                    (src / f"song.{suffix}").write_bytes((samples / raw_name).read_bytes())
                    out = src / "out"
                    cfg = dict(ncm_watch.DEFAULT)
                    cfg.update(watch_dir=str(src), output_dir=str(out), stable_checks=1)
                    watcher = ncm_watch.Watcher(cfg)
                    watcher.scan_once()
                    self.assertEqual((watcher.converted, watcher.failed), (1, 0))
                    produced = list(out.iterdir())
                    self.assertEqual(len(produced), 1, produced)
                    expected = (samples / expected_name).read_bytes()
                    self.assertIn(expected[:32], produced[0].read_bytes()[:4096])

    def test_ximalaya_and_migu_samples(self):
        """x2m/x3m/mg3d algorithm vectors must decrypt through the watcher."""
        samples = ROOT / "samples"
        if not (samples / "test.mg3d").is_file():
            self.skipTest("samples/ not present")
        import os
        old = {k: os.environ.get(k) for k in ("X2M_KEY", "X3M_KEY")}
        os.environ["X2M_KEY"] = "9A5AD506"
        os.environ["X3M_KEY"] = (
            "590206D9CAACD2D373CDBC1AB5979AC457AB4E2113F37C7A26A5AC8BFC50FE97")
        # the upstream test vector was encrypted with libparakeet's own table
        table = (samples / "xmly_scramble_table.txt")
        if table.is_file():
            os.environ["X2M_SCRAMBLE"] = table.read_text("utf-8")
            os.environ["X3M_SCRAMBLE"] = table.read_text("utf-8")
        try:
            from music_unlock.formats import extra
            extra.reload_overrides()
            for name in ("test_xmly.x2m", "test_xmly.x3m", "test.mg3d"):
                with self.subTest(format=name):
                    with tempfile.TemporaryDirectory() as td:
                        src = Path(td)
                        (src / name).write_bytes((samples / name).read_bytes())
                        cfg = dict(ncm_watch.DEFAULT)
                        cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
                        w = ncm_watch.Watcher(cfg)
                        w.scan_once()
                        produced = list((src / "out").glob("*.ogg"))
                        self.assertEqual(len(produced), 1, name)
                        self.assertEqual(produced[0].read_bytes()[:4], b"OggS")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            from music_unlock.formats import extra
            extra.reload_overrides()

    def test_kgm_v4_sample(self):
        """KGM v4 needs the slot key + key tables; the shipped test vector works."""
        samples = ROOT / "samples"
        if not (samples / "test_kgm_v4.kgm").is_file():
            self.skipTest("samples/ not present")
        import os
        old = os.environ.get("KGM_V4_SLOT_KEYS")
        os.environ["KGM_V4_SLOT_KEYS"] = "1:3039415A"
        try:
            with tempfile.TemporaryDirectory() as td:
                src = Path(td)
                (src / "test_kgm_v4.kgm").write_bytes((samples / "test_kgm_v4.kgm").read_bytes())
                cfg = dict(ncm_watch.DEFAULT)
                cfg.update(watch_dir=str(src), output_dir=str(src / "out"), stable_checks=1)
                w = ncm_watch.Watcher(cfg)
                w.scan_once()
                produced = list((src / "out").glob("*.ogg"))
                self.assertEqual(len(produced), 1)
                self.assertEqual(produced[0].read_bytes()[:4], b"OggS")
        finally:
            if old is None:
                os.environ.pop("KGM_V4_SLOT_KEYS", None)
            else:
                os.environ["KGM_V4_SLOT_KEYS"] = old

    def test_platform_scopes_are_separate(self):
        """Each platform watches only its own folder and only its own suffixes."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            netease_dir = root / "netease"
            other_dir = root / "other"
            netease_dir.mkdir()
            other_dir.mkdir()
            build_sample(netease_dir / "a.ncm")
            (other_dir / "b.ncm").write_bytes(b"not really encrypted")
            (netease_dir / "c.txt").write_bytes(b"ignore me")

            qq_dir = root / "qq"
            qq_dir.mkdir()
            (qq_dir / "b.qmc0").write_bytes(b"not really encrypted")

            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {
                "netease": {"watch_dir": str(netease_dir), "enabled": True},
                "qq": {"watch_dir": str(qq_dir), "enabled": True},
            }
            watcher = ncm_watch.Watcher(cfg)
            found = {p.name for p, _out in watcher.iter_ncm()}
            self.assertIn("a.ncm", found)
            self.assertIn("b.qmc0", found)
            # a QQ file in the Netease folder must not be picked up there
            self.assertNotIn("c.txt", found)

    def test_platform_output_dirs_are_separate(self):
        """Each platform scans into its own output folder."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            netease_dir = root / "netease"
            qq_dir = root / "qq"
            netease_out = root / "netease-out"
            qq_out = root / "qq-out"
            for folder in (netease_dir, qq_dir, netease_out, qq_out):
                folder.mkdir()
            build_sample(netease_dir / "a.ncm")
            (qq_dir / "b.qmc0").write_bytes(b"not really encrypted")

            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {
                "netease": {"watch_dir": str(netease_dir),
                            "output_dir": str(netease_out), "enabled": True},
                "qq": {"watch_dir": str(qq_dir),
                       "output_dir": str(qq_out), "enabled": True},
            }
            watcher = ncm_watch.Watcher(cfg)
            found = {p.name: out for p, out in watcher.iter_ncm()}
            self.assertEqual(found, {"a.ncm": netease_out, "b.qmc0": qq_out})

    def test_empty_output_dir_writes_next_to_source(self):
        """Leaving 输出文件夹 empty dumps the audio into the watched folder."""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "song.ncm")
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {
                "netease": {"watch_dir": str(src), "output_dir": "", "enabled": True},
            }
            cfg["stable_checks"] = 1
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual(len(list(src.glob("song.mp3"))), 1)

    def test_output_dir_receives_converted_file(self):
        """A platform output folder holds the audio instead of the source folder."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "watch"
            out = root / "out"
            src.mkdir()
            out.mkdir()
            build_sample(src / "song.ncm")
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {
                "netease": {"watch_dir": str(src), "output_dir": str(out),
                            "enabled": True},
            }
            cfg["stable_checks"] = 1
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            self.assertEqual([p.name for p in out.glob("*.mp3")], ["song.mp3"])
            self.assertEqual(list(src.glob("*.mp3")), [])

    def test_qq_music_sample(self):
        """QQ Music QMC vector must decrypt through the watcher."""
        samples = ROOT / "samples"
        if not (samples / "qmc0_static_raw.bin").is_file():
            self.skipTest("samples/ not present")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            (src / "song.qmc0").write_bytes((samples / "qmc0_static_raw.bin").read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {"qq": {"watch_dir": str(src), "enabled": True}}
            cfg["output_format"] = "all"
            cfg["stable_checks"] = 1
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            produced = list((src).glob("song.*"))
            produced = [p for p in produced if p.suffix != ".qmc0"]
            self.assertEqual(len(produced), 1, produced)
            self.assertGreater(produced[0].stat().st_size, 0)

    def test_kugou_sample(self):
        """Kugou KGM vector must decrypt through the watcher."""
        samples = ROOT / "samples"
        if not (samples / "test_kugou_kgm.dat").is_file():
            self.skipTest("samples/ not present")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            (src / "song.kgm").write_bytes((samples / "test_kugou_kgm.dat").read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {"kugou": {"watch_dir": str(src), "enabled": True}}
            cfg["stable_checks"] = 1
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            produced = [p for p in src.glob("song.*") if p.suffix != ".kgm"]
            self.assertEqual(len(produced), 1, produced)
            self.assertEqual((watcher.converted, watcher.failed), (1, 0))

    def test_kuwo_sample(self):
        """Kuwo KWM vector must decrypt through the watcher."""
        samples = ROOT / "samples"
        if not (samples / "test_kuwo.kwm").is_file():
            self.skipTest("samples/ not present")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            (src / "song.kwm").write_bytes((samples / "test_kuwo.kwm").read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {"kuwo": {"watch_dir": str(src), "enabled": True}}
            cfg["stable_checks"] = 1
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            produced = [p for p in src.glob("song.*") if p.suffix != ".kwm"]
            self.assertEqual(len(produced), 1, produced)

    def test_ximalaya_platform_scope(self):
        """Ximalaya files are only picked up from the Ximalaya folder."""
        samples = ROOT / "samples"
        if not (samples / "test_xmly.x2m").is_file():
            self.skipTest("samples/ not present")
        import os
        old_env = {k: os.environ.get(k) for k in ("X2M_KEY", "X2M_SCRAMBLE")}
        os.environ["X2M_KEY"] = "9A5AD506"
        table = samples / "xmly_scramble_table.txt"
        if table.is_file():
            os.environ["X2M_SCRAMBLE"] = table.read_text("utf-8")
        try:
            from music_unlock.formats import extra
            extra.reload_overrides()
            with tempfile.TemporaryDirectory() as td:
                src = Path(td)
                (src / "song.x2m").write_bytes((samples / "test_xmly.x2m").read_bytes())
                cfg = dict(ncm_watch.DEFAULT)
                cfg["platforms"] = {"ximalaya": {"watch_dir": str(src), "enabled": True}}
                cfg["stable_checks"] = 1
                watcher = ncm_watch.Watcher(cfg)
                watcher.scan_once()
                produced = [p for p in src.glob("song.*") if p.suffix != ".x2m"]
                self.assertEqual(len(produced), 1, produced)
                self.assertEqual(produced[0].read_bytes()[:4], b"OggS")
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            from music_unlock.formats import extra
            extra.reload_overrides()

    def test_migu_platform_scope(self):
        """Migu mg3d files decrypt keyless through the watcher."""
        samples = ROOT / "samples"
        if not (samples / "test.mg3d").is_file():
            self.skipTest("samples/ not present")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            (src / "song.mg3d").write_bytes((samples / "test.mg3d").read_bytes())
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {"migu": {"watch_dir": str(src), "enabled": True}}
            cfg["stable_checks"] = 1
            watcher = ncm_watch.Watcher(cfg)
            watcher.scan_once()
            produced = [p for p in src.glob("song.*") if p.suffix != ".mg3d"]
            self.assertEqual(len(produced), 1, produced)
            self.assertEqual(produced[0].read_bytes()[:4], b"OggS")

    def test_disabled_platform_is_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = root / "off"
            d.mkdir()
            build_sample(d / "x.ncm")
            cfg = dict(ncm_watch.DEFAULT)
            cfg["platforms"] = {
                "netease": {"watch_dir": str(d), "enabled": False},
            }
            watcher = ncm_watch.Watcher(cfg)
            self.assertEqual(list(watcher.iter_ncm()), [])

    def test_legacy_config_is_migrated(self):
        """An old config with a single watch_dir keeps working."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = root / "legacy"
            d.mkdir()
            build_sample(d / "song.ncm")
            cfg = dict(ncm_watch.DEFAULT)
            cfg["watch_dir"] = str(d)
            cfg["platforms"] = ncm_watch.normalize_platforms({}, str(d))
            watcher = ncm_watch.Watcher(cfg)
            self.assertEqual(len(list(watcher.iter_ncm())), 1)

    def test_legacy_global_output_dir_migrates(self):
        """A global output_dir from older configs lands on every platform."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out"
            out.mkdir()
            path = root / "config.json"
            path.write_text(json.dumps({"output_dir": str(out),
                                        "platforms": {"netease": {"watch_dir": "D:/a"}}}),
                            encoding="utf-8")
            cfg = ncm_watch.load_config(path)
            self.assertNotIn("output_dir", cfg)
            for info in cfg["platforms"].values():
                self.assertEqual(info["output_dir"], str(out))

    def test_scan_finds_all_supported_suffixes(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            for suffix in ("ncm", "qmc0", "kgm", "kwm", "mflac", "mgg", "vpr"):
                (src / f"a.{suffix}").write_bytes(b"x")
            cfg = dict(ncm_watch.DEFAULT)
            cfg.update(watch_dir=str(src), stable_checks=1)
            watcher = ncm_watch.Watcher(cfg)
            found = {p.suffix.lower() for p, _out in watcher.iter_ncm()}
            self.assertTrue({".ncm", ".qmc0", ".kgm", ".kwm", ".mflac", ".mgg", ".vpr"} <= found)

    def test_cli_once_mode_converts_immediately(self):
        """--once must dump existing files in a single pass (stability wait disabled)."""
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            build_sample(src / "cli.ncm")
            result = subprocess.run(
                [sys.executable, str(ROOT / "ncm_watch.py"), "--once",
                 "--watch-dir", str(src), "--output-dir", str(src / "out")],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(list((src / "out").glob("*.mp3"))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
