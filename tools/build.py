# -*- coding: utf-8 -*-
"""一键打包：python tools/build.py

调用与 build.bat 相同的 PyInstaller 参数，产物在 dist/ncm-watch.exe。
需要 Python 3.12（lameenc 是 cp312 扩展）。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ARGS = [
    "--noconfirm", "--clean", "--onefile", "--noconsole",
    "--name", "ncm-watch",
    "--icon", "assets/ncm-watch.ico",
    "--paths", "vendor",
    "--add-data", "compat;compat",
    "--add-data", "assets/icon32.b64;assets",
    "--add-data", "assets/qr_wechat.png;assets",
    "--add-data", "assets/qr_alipay.png;assets",
    "--add-binary", "lib/libsndfile_x64.dll;lib",
    "--exclude-module", "rich",
    "--exclude-module", "markdown_it",
    "--exclude-module", "mdurl",
    "--exclude-module", "pygments",
    "--exclude-module", "PIL",
    "ncm_watch.py",
]


def main() -> int:
    if sys.version_info[:2] != (3, 12):
        print(f"warning: expected Python 3.12, got {sys.version.split()[0]}", file=sys.stderr)
    cmd = [sys.executable, "-m", "PyInstaller", *ARGS]
    print(" ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
