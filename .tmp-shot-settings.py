import sys, time, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))
from PIL import ImageGrab
import ctypes
from ctypes import wintypes

cfg = {
    "watch_dir": "",
    "platforms": {
        "netease": {"watch_dir": "C:/CloudMusic/VipSongsDownload", "enabled": True},
        "qq": {"watch_dir": "", "enabled": True},
        "kugou": {"watch_dir": "", "enabled": False},
    },
    "output_dir": "", "output_format": "all", "delete_source": False,
    "recursive": True, "poll_interval": 2.0, "stable_checks": 2,
    "net_timeout": 5, "autostart": True,
}
cfg_path = ROOT / ".tmp-config.json"
cfg_path.write_text(__import__("json").dumps(cfg, ensure_ascii=False), encoding="utf-8")

code = (
    "import sys;sys.path.insert(0,r'%s');sys.path.insert(0,r'%s');"
    "from pathlib import Path;"
    "import settings_gui as g;"
    "g.open_settings(Path(r'%s'), %r, False)"
) % (ROOT, ROOT / "vendor", cfg_path, cfg)
proc = subprocess.Popen([sys.executable, "-c", code])
time.sleep(4)
u = ctypes.windll.user32
u.SetProcessDPIAware()
found = []
@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(h, l):
    if u.IsWindowVisible(h):
        cls = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, cls, 64)
        if cls.value == "TkTopLevel":
            found.append(h)
    return True
u.EnumWindows(cb, 0)
if found:
    r = wintypes.RECT(); u.GetWindowRect(found[0], ctypes.byref(r))
    ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom)).save(ROOT / ".tmp-settings.png")
    print("shot saved", r.right-r.left, r.bottom-r.top)
else:
    print("window not found")
proc.terminate()
