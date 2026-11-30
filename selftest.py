# -*- coding: utf-8 -*-
"""自检入口：python selftest.py

把 tests/test_watch.py 的用例跑一遍（含真实音频转码、标签封面搬运、m4a 兜底、
配置热重载）。打包后的 exe 也可以用它做回归：`ncm-watch.exe --once` + 看日志。
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for extra in (ROOT, ROOT / "vendor", ROOT / "tests", ROOT / "compat"):
    p = str(extra)
    if p not in sys.path:
        sys.path.insert(0, p)

if __name__ == "__main__":
    target = ROOT / "tests" / "test_watch.py"
    if not target.is_file():
        sys.exit(f"missing test file: {target}")
    runpy.run_path(str(target), run_name="__main__")
