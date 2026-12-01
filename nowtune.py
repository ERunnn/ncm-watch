# -*- coding: utf-8 -*-
"""nowtune: watch a Netease Cloud Music download folder and decrypt new .ncm files.

The decrypting engine is ncmdump-py (MIT). This file is only the watching shell:
poll -> wait until the file stops growing -> decrypt -> log -> optional delete source.

Modes:
    (default)              double-click: open the settings window, then run as daemon
    --autostart-launch     launched by HKCU Run: silent daemon, never opens a window
    --worker               worker: internal mode, does the actual watching
    --foreground           single process, no daemon (debugging)
    --once                 scan existing files once and exit (backfill / tests)

In a PyInstaller build, config.json and nowtune.log live next to the .exe,
while the bundled vendor/ and compat/ are read from the temporary _MEIPASS dir.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    BUNDLE_DIR = Path(sys._MEIPASS)                    # type: ignore[attr-defined]
    APP_DIR = Path(sys.executable).resolve().parent    # where the .exe lives
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APP_DIR = BUNDLE_DIR

# compat must be on sys.path for Python 3.13+ (stdlib imghdr was removed).
# In source mode, vendor/ holds ncmdump-py installed with pip --target.
# In a PyInstaller build, vendor/ is analysed at build time (--paths vendor)
# and bundled into the archive, so only the compat shim needs a path entry.
sys.path.insert(0, str(BUNDLE_DIR / "compat"))
if not FROZEN:
    sys.path.insert(0, str(BUNDLE_DIR / "vendor"))

from ncmdump import NeteaseCloudMusicFile  # noqa: E402
from music_unlock.core import decrypt_bytes as unlock_decrypt  # noqa: E402
from music_unlock.formats import DecryptError as UnlockError, _ENCRYPTED_SUFFIXES  # noqa: E402
from music_unlock.formats.extra import decrypt_ximalaya, decrypt_mg3d  # noqa: E402
from music_unlock.formats.kgm_v4 import decrypt_kgm_v4  # noqa: E402
from music_unlock.formats import parakeet  # noqa: E402
from music_unlock.sniff import sniff_audio  # noqa: E402
import transcode  # noqa: E402

LOG = logging.getLogger("nowtune")
DEFAULT_CONFIG = APP_DIR / "config.json"
LOG_FILE = APP_DIR / "nowtune.log"

# .ncm stays on ncmdump-py (cover recovery), qmc/kgm/kwm on music-unlock,
# x2m/x3m/mg3d on the extra module (ported from MIT-licensed sources).
ENCRYPTED_SUFFIXES = tuple(sorted(
    s for s in _ENCRYPTED_SUFFIXES if s.lower() != ".ncm")) + (".x2m", ".x3m", ".mg3d")
ALL_ENCRYPTED_SUFFIXES = ENCRYPTED_SUFFIXES + (".ncm",)

OUTPUT_FORMATS = ("all", "mp3", "flac", "wav", "ogg", "m4a")

# ---------------------------------------------------------------------------
# Supported platforms. Each one owns a set of encrypted suffixes and a list of
# candidate download folders (auto-detect tries them in order).
# ---------------------------------------------------------------------------
PLATFORMS: list[dict] = [
    {
        "key": "netease",
        "name": "网易云音乐",
        "suffixes": (".ncm",),
        "candidates": [
            "CloudMusic/VipSongsDownload",
            "AppData/Local/Netease/CloudMusic/CloudMusic/song",
            "Music/网易云音乐",
            "Music/Netease Cloud Music",
        ],
    },
    {
        "key": "qq",
        "name": "QQ 音乐",
        "suffixes": (
            ".qmc0", ".qmc2", ".qmc3", ".qmc6", ".qmc8", ".qmcflac", ".qmcflac1",
            ".qmcogg", ".qmcogg1", ".tkm", ".mflac", ".mflac0", ".mflac1",
            ".mgg", ".mgg0", ".mgg1", ".mgg2", ".mgg3", ".mma3",
        ),
        "candidates": [
            "Music/QQMusic",
            "Documents/QQMusic",
            "AppData/Roaming/Tencent/QQMusic",
            "AppData/Local/Tencent/QQMusic",
            "Program Files/Tencent/QQMusic",
            "Program Files (x86)/Tencent/QQMusic",
        ],
    },
    {
        "key": "kugou",
        "name": "酷狗音乐",
        "suffixes": (".kgm", ".kgma", ".vpr", ".kgg", ".vgm"),
        "candidates": [
            "Music/KuGou",
            "Music/Kugou",
            "AppData/Roaming/KuGou",
            "AppData/Local/KuGou",
            "Program Files/KuGou",
            "Program Files (x86)/KuGou",
        ],
    },
    {
        "key": "kuwo",
        "name": "酷我音乐",
        "suffixes": (".kwm",),
        "candidates": [
            "Music/Kuwo",
            "Music/KuWo",
            "AppData/Roaming/Kuwo",
            "AppData/Local/Kuwo",
            "Program Files/Kuwo",
        ],
    },
    {
        "key": "ximalaya",
        "name": "喜马拉雅",
        "suffixes": (".x2m", ".x3m"),
        "candidates": [
            "Music/Ximalaya",
            "AppData/Roaming/Ximalaya",
            "AppData/Local/Ximalaya",
            "Program Files/Ximalaya",
        ],
    },
    {
        "key": "migu",
        "name": "咪咕音乐",
        "suffixes": (".mg3d",),
        "candidates": [
            "Music/MiguMusic",
            "AppData/Roaming/MiguMusic",
            "AppData/Local/MiguMusic",
            "Program Files/MiguMusic",
        ],
    },
]
PLATFORM_BY_KEY = {p["key"]: p for p in PLATFORMS}

# Fallback when the decrypted bytes cannot be sniffed: most encrypted suffixes
# imply their audio format (QQ Music's .mflac is FLAC, .mgg is Ogg, ...).
FORMAT_HINTS = {
    ".qmcflac": "flac", ".qmcflac1": "flac", ".mflac": "flac",
    ".mflac0": "flac", ".mflac1": "flac",
    ".qmcogg": "ogg", ".qmcogg1": "ogg", ".mgg": "ogg", ".mgg0": "ogg",
    ".mgg1": "ogg", ".mgg2": "ogg", ".mgg3": "ogg", ".mma3": "ogg",
    ".qmc0": "mp3", ".qmc2": "mp3", ".qmc3": "mp3", ".qmc6": "mp3",
    ".qmc8": "mp3", ".tkm": "mp3",
    ".kgm": "flac", ".kgma": "flac", ".vpr": "flac", ".kgg": "flac",
    ".vgm": "flac", ".kwm": "mp3",
    ".x2m": "m4a", ".x3m": "m4a", ".mg3d": "wav",
}
DEFAULT = {
    "watch_dir": "",          # legacy: empty = auto-detect common download folders
    "platforms": {},          # platform key -> {"watch_dir", "output_dir", "enabled"}
    "output_format": "all",   # "all" = keep original; otherwise filter by extension
    "delete_source": False,   # opt-in; the settings window warns before enabling
    "recursive": True,        # watch subfolders too
    "poll_interval": 2.0,     # seconds between scans
    "stable_checks": 2,       # consecutive scans with unchanged size+mtime before dumping
    "net_timeout": 5,         # network timeout (used when engine fetches a missing cover)
    "autostart": True,        # packaged builds register themselves in HKCU Run on start
}


def setup_log() -> None:
    if LOG.handlers:
        return
    LOG.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    # pythonw / PyInstaller --noconsole give us no stdout at all.
    if sys.stdout is not None:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(fmt)
        LOG.addHandler(stream)

    try:
        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setFormatter(fmt)
        LOG.addHandler(file_handler)
    except OSError as exc:
        LOG.warning("无法写日志文件 %s: %s", LOG_FILE, exc)


def load_config(path: Path, quiet: bool = False) -> dict:
    cfg = dict(DEFAULT)
    legacy_output_dir = ""
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            LOG.warning("配置文件 %s 读取失败，使用默认配置: %s", path, exc)
        else:
            # `output_dir` used to be global; it now lives on each platform.
            legacy_output_dir = str(user.get("output_dir", "") or "")
            unknown = set(user) - set(DEFAULT) - {"output_dir"}
            if unknown:
                LOG.warning("配置文件里有未知字段（已忽略）: %s", ", ".join(sorted(unknown)))
            cfg.update({k: v for k, v in user.items() if k in DEFAULT})
    elif not quiet:
        LOG.warning("配置文件 %s 不存在，使用默认配置", path)
    fmt = str(cfg.get("output_format", "all")).lower()
    if fmt not in OUTPUT_FORMATS:
        LOG.warning("output_format 配置无效（%r），按 all 处理", fmt)
        cfg["output_format"] = "all"
    else:
        cfg["output_format"] = fmt
    cfg["platforms"] = normalize_platforms(
        cfg.get("platforms"), cfg.get("watch_dir", ""), legacy_output_dir)
    return cfg


def normalize_platforms(raw, legacy_watch_dir: str = "",
                        legacy_output_dir: str = "") -> dict:
    """Build the per-platform config, migrating the old single-folder keys.

    The legacy `watch_dir` used to hold one folder for everything; it now acts
    as the shared fallback for platforms that have no folder of their own.
    `output_dir` was global as well and is now copied onto every platform
    (empty output_dir still means "write next to the source file").
    """
    out: dict[str, dict] = {}
    raw = raw if isinstance(raw, dict) else {}
    for platform in PLATFORMS:
        key = platform["key"]
        entry = raw.get(key) if isinstance(raw.get(key), dict) else {}
        watch_dir = str(entry.get("watch_dir", "") or "")
        output_dir = str(entry.get("output_dir", "") or "")
        enabled = entry.get("enabled", True)
        out[key] = {"watch_dir": watch_dir, "output_dir": output_dir,
                    "enabled": bool(enabled)}
    if legacy_watch_dir:
        # old config: the single folder applied to every platform
        for key, entry in out.items():
            if not entry["watch_dir"]:
                entry["watch_dir"] = legacy_watch_dir
    if legacy_output_dir:
        for entry in out.values():
            if not entry["output_dir"]:
                entry["output_dir"] = legacy_output_dir
    return out


def set_autostart(enabled: bool) -> None:
    """Add/remove the HKCU Run entry for silent login launch (no admin rights)."""
    if not FROZEN:
        return  # source runs never touch the registry
    try:
        import winreg
    except ImportError:
        return
    exe = str(Path(sys.executable).resolve())
    value = f'"{exe}" --autostart-launch'
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, "nowtune", 0, winreg.REG_SZ, value)
                LOG.info("已注册开机自启: %s", value)
            else:
                try:
                    winreg.DeleteValue(key, "nowtune")
                    LOG.info("已取消开机自启")
                except FileNotFoundError:
                    pass
            # the project used to be called ncm-watch; drop its stale entry so
            # the old build does not keep launching itself after the rename
            try:
                winreg.DeleteValue(key, "ncm-watch")
            except FileNotFoundError:
                pass
    except OSError as exc:
        LOG.warning("修改开机自启失败: %s", exc)


def setup_autostart() -> None:
    set_autostart(True)


def guess_watch_dir(platform_key: str | None = None) -> Path | None:
    """Best-effort detection of download folders.

    With a platform key only that platform's candidates are tried; without one
    every known candidate is tried (in platform order).
    """
    home = Path.home()
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    roaming = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    drives = [Path("C:/")]

    def resolve(rel: str) -> list[Path]:
        out = []
        rel = rel.replace("/", os.sep)
        for base in (local, roaming, home, Path("C:/")):
            out.append(base / rel)
        return out

    platforms = ([PLATFORM_BY_KEY[platform_key]] if platform_key in PLATFORM_BY_KEY
                  else PLATFORMS)
    for platform in platforms:
        for rel in platform["candidates"]:
            for candidate in resolve(rel):
                if candidate.is_dir():
                    return candidate
    # last resort: the stock install dir of the old Netease client
    stock = Path("C:/CloudMusic/VipSongsDownload")
    if stock.is_dir():
        return stock
    return None


def worker_command() -> list[str]:
    """Command that re-launches this program in worker mode."""
    if FROZEN:
        return [sys.executable, "--worker"]
    return [sys.executable, str(Path(__file__).resolve()), "--worker"]


def acquire_daemon_lock():
    """Windows mutex so only one daemon can run at a time."""
    if sys.platform != "win32":
        return object()
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        kernel32.GetLastError.restype = ctypes.c_uint32
        mutex = kernel32.CreateMutexW(None, False, "nowtune-daemon-v1")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return None
        if _legacy_daemon_running():
            LOG.warning("检测到旧版 ncm-watch 仍在后台运行，请先退出它，避免两个进程重复处理")
        return mutex  # keep the handle alive for the whole daemon lifetime
    except Exception as exc:
        LOG.warning("单实例锁不可用: %s", exc)
        return object()


def _legacy_daemon_running() -> bool:
    """True if a pre-rename (ncm-watch) daemon still holds its mutex."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenMutexW.restype = ctypes.c_void_p
        kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        handle = kernel32.OpenMutexW(0x100000, False, "ncm-watch-daemon-v1")
        if not handle:
            return False
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle(handle)
        return True
    except Exception:
        return False


def daemon_already_running() -> bool:
    """Probe the mutex without keeping it (used by the settings window)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenMutexW.restype = ctypes.c_void_p
        kernel32.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
        handle = kernel32.OpenMutexW(0x100000, False, "nowtune-daemon-v1")  # SYNCHRONIZE
        if not handle:
            return False
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle(handle)
        return True
    except Exception:
        return False


def run_daemon(lock=None) -> int:
    """Supervise a worker process, restarting it if it ever exits."""
    if lock is None:
        lock = acquire_daemon_lock()
        if lock is None:
            LOG.info("守护进程已在运行，本次启动退出")
            return 0

    LOG.info("守护模式启动，config=%s，log=%s", DEFAULT_CONFIG, LOG_FILE)
    failures = 0
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    while True:
        try:
            child = subprocess.Popen(worker_command(), creationflags=no_window)
        except OSError as exc:
            LOG.error("无法启动工作进程: %s", exc)
            return 1

        LOG.info("工作进程已启动 pid=%d", child.pid)
        started = time.monotonic()
        code = child.wait()
        elapsed = time.monotonic() - started

        if code == 0 and elapsed > 30:
            failures = 0
        else:
            failures += 1
        # Escalating backoff keeps a broken config from flooding the log.
        if failures >= 30:
            delay = 600
        elif failures >= 5:
            delay = 60
        else:
            delay = 5
        LOG.warning("工作进程退出 (code=%s, 运行 %.1fs)，%d 秒后重启（连续第 %d 次）",
                    code, elapsed, delay, failures)
        time.sleep(delay)


class Watcher:
    def __init__(self, cfg: dict, config_path: Path | None = None) -> None:
        self.config_path = config_path
        self.config_mtime = self._read_mtime()
        self.apply_config(cfg)
        self.pending: dict[Path, tuple[int, int, int]] = {}  # path -> (size, mtime_ns, stable_count)
        self.done: set[tuple[str, int, int]] = set()
        self.converted = 0
        self.failed = 0

    def _read_mtime(self) -> int | None:
        if self.config_path is None:
            return None
        try:
            return self.config_path.stat().st_mtime_ns
        except OSError:
            return None

    def apply_config(self, cfg: dict) -> None:
        self.cfg = cfg
        # (watch dir, allowed suffixes, output dir or None) per enabled platform
        self.platform_dirs: list[tuple[Path, tuple[str, ...], Path | None]] = []
        for platform in PLATFORMS:
            entry = cfg.get("platforms", {}).get(platform["key"], {})
            if not entry.get("enabled", True):
                continue
            raw = str(entry.get("watch_dir", "") or "")
            if not raw:
                continue
            out = str(entry.get("output_dir", "") or "")
            self.platform_dirs.append((
                Path(raw).expanduser(),
                tuple(platform["suffixes"]),
                Path(out).expanduser() if out else None,
            ))
        # legacy single-folder mode: watch it for every known suffix
        legacy = str(cfg.get("watch_dir", "") or "")
        if legacy and not self.platform_dirs:
            legacy_out = str(cfg.get("output_dir", "") or "")
            self.platform_dirs = [(
                Path(legacy).expanduser(),
                ALL_ENCRYPTED_SUFFIXES,
                Path(legacy_out).expanduser() if legacy_out else None,
            )]
        self.watch_dir = (self.platform_dirs[0][0] if self.platform_dirs
                          else Path(legacy).expanduser())

    def reload_if_changed(self) -> bool:
        """Pick up settings written by a second double-click, without a restart."""
        mtime = self._read_mtime()
        if mtime is None or mtime == self.config_mtime:
            return False
        self.config_mtime = mtime
        cfg = load_config(self.config_path, quiet=True)  # type: ignore[arg-type]
        self.apply_config(cfg)
        self.pending.clear()
        LOG.info("配置已重载：监控 %s，输出格式 %s", self.watch_dir, cfg["output_format"])
        return True

    def iter_ncm(self):
        """Yield (file, output dir or None) for every supported encrypted file."""
        seen: set[Path] = set()
        for directory, suffixes, out_dir in self.platform_dirs:
            if not directory.is_dir():
                continue
            candidates = (directory.rglob("*") if self.cfg["recursive"]
                          else directory.iterdir())
            for path in candidates:
                if not path.is_file() or path.name.startswith("."):
                    continue
                if path.suffix.lower() not in suffixes:
                    continue
                if path in seen:
                    continue
                seen.add(path)
                yield path, out_dir

    def scan_once(self) -> None:
        for path, out_dir in self.iter_ncm():
            self._check(path, out_dir)

    def _check(self, path: Path, out_dir: Path | None = None) -> None:
        try:
            st = path.stat()
        except OSError:
            self.pending.pop(path, None)
            return

        if st.st_size == 0:  # placeholder created by the client; not written yet
            self.pending.pop(path, None)
            return

        key = (str(path).casefold(), st.st_size, st.st_mtime_ns)
        if key in self.done:
            return

        prev = self.pending.get(path)
        if prev and prev[0] == st.st_size and prev[1] == st.st_mtime_ns:
            stable_count = prev[2] + 1
        else:
            stable_count = 1
        self.pending[path] = (st.st_size, st.st_mtime_ns, stable_count)

        if stable_count < int(self.cfg["stable_checks"]):
            return

        self.pending.pop(path, None)
        self.done.add(key)
        self._convert(path, out_dir)

    def _decrypt_to(self, path: Path, staging: Path) -> str:
        """Decrypt `path` into `staging` (without suffix); return the real format.

        .ncm keeps the original ncmdump-py path (metadata + cover recovery).
        All other encrypted suffixes go through music-unlock (MIT, stdlib only).
        """
        if path.suffix.lower() == ".ncm":
            try:
                ncm = NeteaseCloudMusicFile(path).decrypt()
                fmt = ncm.music_metadata.format.lower()
                if not re.fullmatch(r"[a-z0-9]{2,5}", fmt):
                    raise ValueError(f"元数据里的格式字段非法（{fmt!r}）")
                ncm.dump_music(staging)
                return fmt
            except Exception:
                # Some .ncm variants use a different AES core key. Retry with
                # the libparakeet-compatible decoder before giving up.
                data = path.read_bytes()
                result = self._fallback_decrypt(data, ".ncm")
                if result is None:
                    raise
                return self._stage_result(result, staging, ".ncm")

        suffix = path.suffix.lower()
        data = path.read_bytes()
        try:
            if suffix in (".x2m", ".x3m"):
                result = decrypt_ximalaya(data, x3=(suffix == ".x3m"))
            elif suffix == ".mg3d":
                result = decrypt_mg3d(data)
            elif suffix in (".kgm", ".kgma", ".vpr", ".kgg"):
                # KGM v4 needs external key tables; v2/v3 do not. Try v4 first only
                # when the file declares version 4, else fall back to music-unlock.
                if len(data) >= 0x18 and int.from_bytes(data[0x14:0x18], "little") == 4:
                    result = decrypt_kgm_v4(data)
                else:
                    result = unlock_decrypt(data, suffix)
            else:
                result = unlock_decrypt(data, suffix)
        except Exception:
            result = None

        # 主后端报错或者解出来不是音频时，再试 libparakeet 兼容实现。
        # 这样旧格式继续走原路径，新格式才用新算法，互不干扰。
        if result is None or not sniff_audio(result.data):
            fallback = self._fallback_decrypt(data, suffix)
            if fallback is not None and sniff_audio(fallback.data):
                result = fallback

        if result is None:
            raise UnlockError("解密失败")
        return self._stage_result(result, staging, suffix)

    @staticmethod
    def _fallback_decrypt(data: bytes, suffix: str):
        """Try libparakeet-compatible variants; return None when unavailable."""
        candidates = []
        if suffix == ".ncm":
            candidates.append(parakeet.decrypt_ncm)
        elif suffix == ".kwm":
            candidates.append(parakeet.decrypt_kwm_v1)
        elif suffix in PLATFORM_BY_KEY["qq"]["suffixes"]:
            candidates.append(parakeet.decrypt_qmc)
            if parakeet.support_qmc1_static():
                candidates.append(parakeet.decrypt_qmc1_static)
        for decoder in candidates:
            try:
                result = decoder(data)
                if result.data:
                    return result
            except Exception:
                continue
        return None

    @staticmethod
    def _stage_result(result, staging: Path, suffix: str) -> str:
        fmt = (sniff_audio(result.data) or "").lstrip(".").lower()
        if not fmt:
            # sniff failed: fall back to what the suffix implies
            fmt = FORMAT_HINTS.get(suffix, "").lower()
        if not re.fullmatch(r"[a-z0-9]{2,5}", fmt):
            raise ValueError(f"无法识别解密后的音频格式（{fmt!r}）")
        staged = staging.with_suffix("." + fmt)
        staged.write_bytes(result.data)
        return fmt

    def _convert(self, path: Path, output_dir: Path | None = None) -> None:
        # staging must exist before we know the format, so use a neutral path
        stage_root = (output_dir or path.parent) / "_ncmwatch_staging"
        stage_root.parent.mkdir(parents=True, exist_ok=True)
        try:
            fmt = self._decrypt_to(path, stage_root)
        except (UnlockError, ValueError, OSError) as exc:
            self.failed += 1
            LOG.error("解密失败 %s: %s", path, exc)
            LOG.debug("解密失败堆栈", exc_info=True)
            return
        except Exception as exc:
            self.failed += 1
            LOG.error("解密失败 %s: %s", path, exc)
            LOG.debug("解密失败堆栈", exc_info=True)
            return

        wanted = self.cfg["output_format"]
        target = fmt
        transcoding = False
        if wanted != "all" and wanted != fmt:
            if transcode.can_transcode(fmt, wanted):
                target = wanted
                transcoding = True
            else:
                # e.g. m4a source: libsndfile cannot decode it, keep original
                LOG.info("%s 是 %s，无法转成 %s，按原格式输出", path.name, fmt, wanted)

        out_dir = output_dir or path.parent
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.failed += 1
            LOG.error("无法创建输出目录 %s: %s", out_dir, exc)
            return

        out_path = out_dir / (path.stem + "." + target)
        staged = stage_root.with_suffix("." + fmt)
        if out_path.exists() and out_path.stat().st_size > 0:
            LOG.info("输出已存在，跳过 %s -> %s", path.name, out_path.name)
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass
            return

        try:
            # Both backends wrote the decrypted audio to a dot-free staging name.
            # pathlib treats the last dot in a song name as a suffix ("feat. X"),
            # so never derive the staging path from the user's filename.
            if not staged.exists() or staged.stat().st_size == 0:
                self.failed += 1
                LOG.error("转换结果为空 %s -> %s", path, staged)
                return

            if transcoding:
                # decrypt to the original format first, then re-encode
                written = staged
                if not written.exists() or written.stat().st_size == 0:
                    self.failed += 1
                    LOG.error("转换结果为空 %s -> %s", path, written)
                    return
                try:
                    transcode.transcode(written, out_path, target)
                    transcode.copy_metadata(written, out_path)
                    written.unlink()
                    written = out_path  # final artifact is the transcoded file
                except Exception as exc:
                    # fall back to the original format instead of losing the song
                    out_path.unlink(missing_ok=True)
                    final = out_dir / (path.stem + "." + fmt)
                    final.unlink(missing_ok=True)
                    written.replace(final)
                    LOG.error("转码失败 %s: %s，已保留原格式 %s", path.name, exc, fmt)
                    written = final
            else:
                written = staged
                if written != out_path:
                    written.replace(out_path)
                written = out_path
        except Exception as exc:
            self.failed += 1
            LOG.error("写出失败 %s: %s", path, exc)
            LOG.debug("写出失败堆栈", exc_info=True)
            return
        finally:
            # never leave the staging file behind, whatever happened above
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass

        if not written.exists() or written.stat().st_size == 0:
            self.failed += 1
            LOG.error("转换结果为空 %s -> %s", path, written)
            return

        self.converted += 1
        if transcoding:
            LOG.info("转换成功 %s: %s -> %s (%d bytes, 已转成 %s)",
                     path.name, fmt, written.name, written.stat().st_size, target)
        else:
            LOG.info("转换成功 %s -> %s (%d bytes)", path.name, written.name, written.stat().st_size)

        if self.cfg["delete_source"]:
            try:
                path.unlink()
                LOG.info("已删除源文件 %s", path.name)
            except OSError as exc:
                LOG.warning("删除源文件失败 %s: %s", path, exc)

        self._copy_lyrics(path, out_dir)

    def _copy_lyrics(self, ncm_path: Path, out_dir: Path) -> None:
        """Keep the .lrc next to the converted audio when output lives elsewhere.
        Netease writes .lrc beside the .ncm; players only find it by same name."""
        if out_dir == ncm_path.parent:
            return
        src = ncm_path.parent / (ncm_path.stem + ".lrc")
        if not src.is_file():
            return
        dst = out_dir / (ncm_path.stem + ".lrc")
        if dst.exists():
            return
        try:
            dst.write_bytes(src.read_bytes())
            LOG.info("已复制歌词 %s -> %s", src.name, dst.name)
        except OSError as exc:
            LOG.warning("复制歌词失败 %s: %s", src.name, exc)


def open_settings(config_path: Path) -> bool:
    """Show the settings window. Returns True if the user saved."""
    from settings_gui import open_settings as _open
    return _open(config_path, load_config(config_path, quiet=True), daemon_already_running())


def raise_existing_settings_window() -> bool:
    """Bring an already open settings window to the front.

    The window has no system title bar, so once the user clicks another
    program it sinks behind everything and looks like it vanished. Double
    clicking the exe again should give that window back, not open a second
    copy. Returns True when an existing window was raised.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32

        # ctypes defaults every return value to a 32-bit int, which truncates
        # 64-bit handles and silently breaks everything that follows.
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]

        def process_path(pid: int) -> str:
            handle = k.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
            if not handle:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(32768)
                size = ctypes.c_ulong(len(buf))
                if not k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    return ""
                return buf.value
            finally:
                k.CloseHandle(handle)

        mine = str(Path(sys.executable).resolve()).lower()
        found: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _lparam):
            if not u.IsWindowVisible(hwnd):
                return True
            cls = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(hwnd, cls, 64)
            if cls.value != "TkTopLevel":
                return True
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if process_path(pid.value).lower() == mine:
                found.append(hwnd)
            return True

        u.EnumWindows(callback, 0)
        if not found:
            return False
        hwnd = found[0]
        u.ShowWindow(hwnd, 9)            # SW_RESTORE
        u.SetForegroundWindow(hwnd)
        u.BringWindowToTop(hwnd)
        LOG.info("已把已打开的设置窗口切到前台")
        return True
    except Exception as exc:
        LOG.debug("查找已打开的设置窗口失败: %s", exc)
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="监控网易云下载目录，自动解密新增的 .ncm 文件")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="配置文件路径")
    parser.add_argument("--once", action="store_true", help="只扫描一次后退出（补扫存量 / 测试）")
    parser.add_argument("--foreground", action="store_true", help="前台单进程运行（调试用）")
    parser.add_argument("--watch-dir", help="覆盖配置里的监控目录")
    parser.add_argument("--output-dir", help="覆盖所有平台的输出目录")
    parser.add_argument("--delete-source", action="store_true", help="覆盖配置：成功后删除 .ncm")
    parser.add_argument("--autostart-launch", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    setup_log()

    if not (args.worker or args.foreground or args.once):
        if args.autostart_launch:
            cfg = load_config(Path(args.config), quiet=True)
            if cfg.get("autostart", True):
                setup_autostart()
            return run_daemon()
        # A normal double-click opens the settings window first. Saving it writes
        # config.json; a running worker picks the change up via mtime polling.
        if raise_existing_settings_window():
            return 0
        saved = open_settings(Path(args.config))
        if not saved:
            LOG.info("用户取消设置，退出")
            return 0
        lock = acquire_daemon_lock()
        if lock is None:
            LOG.info("后台已在运行，设置已保存并将自动生效")
            return 0
        cfg = load_config(Path(args.config), quiet=True)
        if cfg.get("autostart", True):
            setup_autostart()
        else:
            set_autostart(False)
        return run_daemon(lock)

    cfg = load_config(Path(args.config))
    if args.watch_dir:
        # CLI override applies to every platform (legacy behaviour)
        cfg["watch_dir"] = args.watch_dir
        cfg["platforms"] = normalize_platforms(cfg.get("platforms"), args.watch_dir)
    if args.output_dir:
        # CLI override applies to every platform as well
        cfg["output_dir"] = args.output_dir
        for entry in cfg["platforms"].values():
            entry["output_dir"] = args.output_dir
    if args.delete_source:
        cfg["delete_source"] = True

    if not any(entry["watch_dir"] for entry in cfg["platforms"].values()):
        detected = guess_watch_dir()
        if detected:
            LOG.info("自动探测到下载目录: %s", detected)
            for entry in cfg["platforms"].values():
                entry["watch_dir"] = str(detected)
        else:
            LOG.error("未找到任何音乐平台的下载目录，请在设置窗口里填写")
            return 2

    watcher = Watcher(cfg, config_path=None if (args.watch_dir or args.output_dir) else Path(args.config))
    if not watcher.platform_dirs:
        LOG.error("没有可用的监控目录，请在设置窗口里填写")
        return 2

    # ncmdump-py fetches a missing album cover without its own timeout.
    try:
        socket.setdefaulttimeout(float(cfg["net_timeout"]))
    except (TypeError, ValueError):
        LOG.warning("net_timeout 配置无效，使用默认 5 秒")
        socket.setdefaulttimeout(5)

    folders = "、".join(
        f"{d}（输出: {o if o else '同目录'}）" for d, _suffixes, o in watcher.platform_dirs)
    LOG.info("开始监控 %s（格式: %s，间隔 %ss）",
             folders, cfg["output_format"], cfg["poll_interval"])

    if args.once:
        # Existing files are already fully written; no need to wait for stability.
        cfg["stable_checks"] = 1
        watcher.cfg = cfg
        watcher.scan_once()
        LOG.info("单次扫描结束：成功 %d，失败 %d", watcher.converted, watcher.failed)
        return 0

    try:
        while True:
            watcher.reload_if_changed()
            watcher.scan_once()
            try:
                time.sleep(max(0.5, float(cfg["poll_interval"])))
            except (TypeError, ValueError):
                time.sleep(2.0)
    except KeyboardInterrupt:
        LOG.info("已停止。本次运行：成功 %d，失败 %d", watcher.converted, watcher.failed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
