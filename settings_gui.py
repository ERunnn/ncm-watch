# -*- coding: utf-8 -*-
"""Settings window for ncm-watch (stdlib tkinter only, styled with ttk 'clam')."""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

FORMATS = [
    ("all", "默认格式"),
    ("mp3", "统一转成 MP3"),
    ("flac", "统一转成 FLAC"),
    ("wav", "统一转成 WAV"),
    ("ogg", "统一转成 OGG"),
]


def _asset_file(name: str) -> Path | None:
    """assets/<name>, resolved both in a PyInstaller bundle and from source."""
    bases = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(Path(meipass))
    bases.append(Path(__file__).resolve().parent)
    for base in bases:
        p = base / "assets" / name
        if p.is_file():
            return p
    return None


def _paint_caption(win) -> None:
    """Force a white title bar with dark text instead of the system accent
    colour. Windows 11 (build 22000+) only; silently no-ops elsewhere."""
    try:
        import ctypes
        from ctypes import wintypes
        dwm = ctypes.windll.dwmapi
        hwnd = wintypes.HWND(int(win.wm_frame(), 16))

        def set_attr(attr: int, colorref: int) -> None:
            value = ctypes.c_int(colorref)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value),
                                      ctypes.sizeof(value))

        set_attr(35, 0x00FFFFFF)   # DWMWA_CAPTION_COLOR (COLORREF 0x00BBGGRR) = white
        set_attr(36, 0x0028231F)   # DWMWA_TEXT_COLOR  ~ #1F2328
        set_attr(34, 0x00EBE7E4)   # DWMWA_BORDER_COLOR ~ #E4E7EB
    except Exception:
        pass


def _center_over(parent, win) -> None:
    """Centre a Toplevel's OUTER frame over the parent's outer frame.
    geometry() anchors the client area, so the title-bar offset is compensated."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        rp, rc = wintypes.RECT(), wintypes.RECT()
        u.GetWindowRect(int(parent.wm_frame(), 16), ctypes.byref(rp))
        u.GetWindowRect(int(win.wm_frame(), 16), ctypes.byref(rc))
        pw, ph = rp.right - rp.left, rp.bottom - rp.top
        cw, ch = rc.right - rc.left, rc.bottom - rc.top
        dx = win.winfo_x() - rc.left     # client offset inside its own frame
        dy = win.winfo_y() - rc.top
        win.geometry(f"+{rp.left + (pw - cw) // 2 + dx}+{rp.top + (ph - ch) // 2 + dy}")
    except Exception:
        pass


def _modal(parent, title_text: str, body_text: str, buttons: list[tuple[str, str]]) -> int:
    """Own modal dialog (native messagebox cannot be centred over the parent).
    buttons: [(label, 'primary'|'ghost'), ...] laid out right-to-left.
    Returns the chosen index, or -1 when closed via the X."""
    import tkinter as tk

    top = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    top.title("")
    top.configure(bg=CARD)
    top.resizable(False, False)
    icon = _load_icon32()
    if icon is not None:
        top.iconphoto(True, icon)
        top._icon = icon  # keep a reference alive
    if parent is not None:
        top.transient(parent)
    try:
        top.grab_set()
    except tk.TclError:
        pass

    if title_text:
        tk.Label(top, text=title_text, bg=CARD, fg=TEXT,
                 font=("Microsoft YaHei UI", 11, "bold"),
                 anchor="w", justify="left").pack(fill="x", padx=22, pady=(12, 4))
    tk.Label(top, text=body_text, bg=CARD, fg=TEXT, font=FONT,
             anchor="w", justify="left", wraplength=430).pack(fill="x", padx=22, pady=(0, 12))

    result = {"idx": -1}

    def choose(idx: int) -> None:
        result["idx"] = idx
        top.destroy()

    row = tk.Frame(top, bg=CARD)
    row.pack(fill="x", padx=22, pady=(0, 14))
    for idx in range(len(buttons) - 1, -1, -1):
        text, kind = buttons[idx]
        primary = kind == "primary"
        tk.Button(
            row, text=text, command=lambda i=idx: choose(i),
            font=FONT, cursor="hand2", relief="flat", bd=0, padx=20, pady=7,
            bg=ACCENT if primary else "#EDEFF2",
            fg="white" if primary else TEXT,
            activebackground=ACCENT_HOVER if primary else "#E2E5EA",
            activeforeground="white" if primary else TEXT,
        ).pack(side="right", padx=(8, 0))

    top.protocol("WM_DELETE_WINDOW", lambda: choose(-1))
    top.update_idletasks()
    _center_over(parent, top)
    _paint_caption(top)
    if parent is not None:
        top.focus_force()
    top.wait_window()
    return result["idx"]


def confirm_delete_ncm(delete_var, parent=None) -> None:
    """Confirm before enabling source deletion: Netease loses the track."""
    if not delete_var.get():
        return
    choice = _modal(
        parent,
        "开启「删除 .ncm」？",
        "开启后，转换成功会删除 .ncm 源文件。\n\n"
        "注意：删除后网易云客户端「下载管理 → 已下载」里的这首单曲将无法识别、"
        "不能播放，只保留转换出来的音频文件。\n\n确定要开启吗？",
        [("是", "primary"), ("否", "ghost")],
    )
    if choice != 0:
        delete_var.set(False)


def _show_info(parent, title_text: str, body_text: str) -> None:
    _modal(parent, title_text, body_text, [("知道了", "primary")])


def show_feed_token(parent) -> None:
    """「投喂 Token」：微信/支付宝收款码弹窗（与台词匠 / V2Live 同款）。"""
    import tkinter as tk

    win = tk.Toplevel(parent)
    win.title("投喂 Token")
    win.configure(bg=CARD)
    win.resizable(False, False)
    win.transient(parent)
    try:
        win.grab_set()
    except tk.TclError:
        pass

    tk.Label(
        win,
        text="如果这个小工具帮到了你，\n欢迎投喂作者一个 Token 续续命 (๑•̀ㅂ•́)و✧",
        bg=CARD, fg=TEXT, font=FONT, justify="center",
    ).pack(padx=26, pady=(18, 14))

    row = tk.Frame(win, bg=CARD)
    row.pack(padx=20)
    kept = []  # keep PhotoImage refs alive
    for img_name, label, kao in (
        ("qr_wechat.png", "微信", "(๑´ㅂ`๑)"),
        ("qr_alipay.png", "支付宝", "(≧▽≦)"),
    ):
        col = tk.Frame(row, bg=CARD)
        col.pack(side="left", padx=14)
        path = _asset_file(img_name)
        if path is not None:
            try:
                photo = tk.PhotoImage(file=str(path))
                kept.append(photo)
                tk.Label(col, image=photo, bg=CARD).pack()
            except tk.TclError:
                tk.Label(col, text="（二维码缺失）", bg=CARD, fg=MUTED).pack(pady=40)
        else:
            tk.Label(col, text="（二维码缺失）", bg=CARD, fg=MUTED).pack(pady=40)
        tk.Label(col, text=f"{label} {kao}", bg=CARD, fg=TEXT, font=FONT).pack(pady=(8, 0))

    tk.Button(
        win, text="谢谢老板 (*^▽^*)", command=win.destroy,
        bg=ACCENT, fg="white", activebackground=ACCENT_HOVER,
        activeforeground="white", relief="flat", bd=0,
        font=FONT, cursor="hand2", padx=18, pady=7,
    ).pack(fill="x", padx=26, pady=(16, 18))

    win.update_idletasks()
    _center_over(parent, win)
    _paint_caption(win)
    win.wait_window()

# Palette: pure red (#FF0000) on a light, card-based surface.
ACCENT = "#FF0000"
ACCENT_HOVER = "#CC0000"
BG = "#F3F4F6"
CARD = "#FFFFFF"
BORDER = "#E4E7EB"
TEXT = "#1F2329"
MUTED = "#8A9099"
FONT = ("Microsoft YaHei UI", 9)


def _load_icon32():
    """32x32 png (base64, generated from assets/logo.png) for the title bar."""
    try:
        data = base64.b64decode(Path(__file__).with_name("assets").joinpath("icon32.b64").read_text("ascii"))
        import tkinter as tk
        return tk.PhotoImage(data=data)
    except Exception:
        return None


def open_settings(config_path: Path, cfg: dict, running: bool) -> bool:
    """Modal settings dialog. Returns True only when the user clicked Save."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("")  # logo only: the title-bar text is intentionally empty
    root.configure(bg=BG)
    root.resizable(False, False)
    icon = _load_icon32()
    if icon is not None:
        root.iconphoto(True, icon)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=BG, foreground=TEXT, font=FONT)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("Hint.TLabel", background=CARD, foreground=MUTED)
    style.configure("Title.TLabel", background=CARD, foreground=TEXT,
                    font=("Microsoft YaHei UI", 12, "bold"))
    style.configure("Card.TEntry", fieldbackground="white", foreground=TEXT,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                    insertcolor=ACCENT, padding=6)
    style.map("Card.TEntry", bordercolor=[("focus", ACCENT)])
    style.configure("Card.TCombobox", fieldbackground="white", background=BORDER,
                    foreground=TEXT, bordercolor=BORDER, arrowcolor=TEXT, padding=6)
    style.map("Card.TCombobox",
              fieldbackground=[("readonly", "white")],
              bordercolor=[("focus", ACCENT)])
    style.configure("Card.TCheckbutton", background=CARD, foreground=TEXT,
                    focuscolor=CARD, padding=2)
    style.map("Card.TCheckbutton",
              background=[("active", CARD)],
              indicatorcolor=[("selected", ACCENT), ("!selected", "#C9CDD3")])
    style.configure("Primary.TButton", background=ACCENT, foreground="white",
                    borderwidth=0, padding=(22, 8))
    style.map("Primary.TButton",
              background=[("pressed", ACCENT_HOVER), ("active", ACCENT_HOVER), ("!active", ACCENT)],
              foreground=[("!active", "white"), ("active", "white")])
    style.configure("Ghost.TButton", background=CARD, foreground=TEXT,
                    bordercolor=BORDER, borderwidth=1, padding=(16, 8))
    style.map("Ghost.TButton",
              background=[("active", "#EDEFF2")],
              foreground=[("!active", TEXT)])
    style.configure("Browse.TButton", background="#EDEFF2", foreground=TEXT,
                    borderwidth=0, padding=(10, 6))
    style.map("Browse.TButton", background=[("active", "#E2E5EA")])
    style.configure("Link.TButton", background=CARD, foreground=ACCENT,
                    borderwidth=0, padding=(10, 8))
    style.map("Link.TButton",
              background=[("active", CARD), ("pressed", CARD)],
              foreground=[("active", ACCENT_HOVER)])
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background="#EDEFF2", foreground=MUTED,
                    padding=(14, 7), borderwidth=0)
    style.map("TNotebook.Tab",
              background=[("selected", CARD), ("active", "#E2E5EA")],
              foreground=[("selected", TEXT), ("active", TEXT)])
    style.configure("TNotebook.Tab", font=("Microsoft YaHei UI", 9))

    saved = {"ok": False}

    def guess_for(platform_key: str) -> str:
        try:
            from ncm_watch import guess_watch_dir
            found = guess_watch_dir(platform_key)
            return str(found) if found else ""
        except Exception:
            return ""

    output = tk.StringVar(value=cfg.get("output_dir") or "")
    fmt = tk.StringVar(value=cfg.get("output_format", "all"))
    delete = tk.BooleanVar(value=bool(cfg.get("delete_source", False)))
    recursive = tk.BooleanVar(value=bool(cfg.get("recursive", True)))
    autostart = tk.BooleanVar(value=bool(cfg.get("autostart", True)))

    def browse(var: tk.StringVar, title: str) -> None:
        start = var.get() or str(Path.home())
        picked = filedialog.askdirectory(title=title, initialdir=start)
        if picked:
            var.set(picked)

    # ---- platform tabs -----------------------------------------------------
    try:
        from ncm_watch import PLATFORMS, normalize_platforms
    except Exception:
        PLATFORMS = []
        normalize_platforms = None

    saved_platforms = normalize_platforms(cfg.get("platforms"), cfg.get("watch_dir", "")) \
        if normalize_platforms else {}
    platform_vars: dict[str, tuple[tk.StringVar, tk.BooleanVar]] = {}

    def _autodetect(var: tk.StringVar, key: str, name: str) -> None:
        found = guess_for(key)
        if found:
            var.set(found)
        else:
            from ncm_watch import PLATFORM_BY_KEY
            rel = "、".join(PLATFORM_BY_KEY[key]["candidates"][:3])
            messagebox.showinfo(name, f"没有自动找到{name}的下载目录。\n\n"
                                      f"已尝试：\n{rel}\n\n请用「浏览…」手动选择。")

    def _dir_state(var: tk.StringVar, label: ttk.Label, name: str) -> None:
        raw = var.get().strip()
        if not raw:
            label.config(text="未设置 — 该平台不会被监控")
            return
        path = Path(raw)
        if not path.is_dir():
            label.config(text="目录不存在")
            return
        try:
            count = sum(1 for _ in path.iterdir())
        except OSError:
            count = 0
        label.config(text=f"目录存在（{count} 个条目）")

    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=16, pady=(10, 0))

    for platform in PLATFORMS:
        key = platform["key"]
        name = platform["name"]
        suffixes = platform["suffixes"]
        entry = saved_platforms.get(key, {"watch_dir": "", "enabled": True})
        tab = ttk.Frame(notebook, style="Card.TFrame", padding=(18, 14))
        notebook.add(tab, text=name)

        tab.columnconfigure(1, weight=1)

        pdir = tk.StringVar(value=entry.get("watch_dir", ""))
        penabled = tk.BooleanVar(value=bool(entry.get("enabled", True)))
        platform_vars[key] = (pdir, penabled)

        head = ttk.Frame(tab, style="Card.TFrame")
        head.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(head, text=name, style="Title.TLabel").pack(side="left")
        ttk.Label(head, text=f"  {len(suffixes)} 种加密格式",
                  style="Hint.TLabel").pack(side="left")

        ttk.Label(tab, text="下载目录", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", pady=(14, 0))
        ttk.Entry(tab, textvariable=pdir, style="Card.TEntry", width=34).grid(
            row=1, column=1, sticky="ew", padx=(14, 8), pady=(14, 0))
        ttk.Button(tab, text="浏览…", style="Browse.TButton", width=6,
                   command=lambda v=pdir, n=name: browse(v, f"选择{n}下载目录")).grid(
            row=1, column=2, pady=(14, 0))
        ttk.Button(tab, text="自动识别", style="Browse.TButton", width=8,
                   command=lambda v=pdir, k=key, n=name: _autodetect(v, k, n)).grid(
            row=1, column=3, padx=(6, 0), pady=(14, 0))

        suffix_text = " ".join(suffixes[:8])
        if len(suffixes) > 8:
            suffix_text += " …"
        ttk.Label(tab, text=f"支持 {suffix_text}", style="Hint.TLabel").grid(
            row=2, column=1, columnspan=3, sticky="w", padx=(14, 0), pady=(3, 0))

        state = ttk.Label(tab, text="", style="Hint.TLabel")
        state.grid(row=3, column=1, columnspan=3, sticky="w", padx=(14, 0), pady=(2, 0))
        pdir.trace_add("write", lambda *_a, v=pdir, s=state, n=name: _dir_state(v, s, n))
        _dir_state(pdir, state, name)

        # enable switch on its own row
        row = tk.Frame(tab, bg=CARD)
        row.grid(row=4, column=0, columnspan=4, sticky="w", pady=(14, 0))
        tk.Checkbutton(row, variable=penabled, bg=CARD, activebackground=CARD,
                       highlightthickness=0, relief="flat", bd=0,
                       cursor="hand2").pack(side="left")
        tk.Label(row, text="监控这个平台", bg=CARD, fg=TEXT, font=FONT).pack(
            side="left", padx=(6, 0))

    # ---- general tab -------------------------------------------------------
    general = ttk.Frame(notebook, style="Card.TFrame", padding=(18, 14))
    notebook.add(general, text="通用设置")
    general.columnconfigure(1, weight=1)

    ttk.Label(general, text="输出目录", style="Card.TLabel").grid(
        row=0, column=0, sticky="w", pady=(4, 0))
    ttk.Entry(general, textvariable=output, style="Card.TEntry", width=34).grid(
        row=0, column=1, sticky="ew", padx=(14, 8), pady=(4, 0))
    ttk.Button(general, text="浏览…", style="Browse.TButton", width=6,
               command=lambda: browse(output, "选择输出目录")).grid(
        row=0, column=2, pady=(4, 0))
    ttk.Label(general, text="留空则输出到源文件所在目录", style="Hint.TLabel").grid(
        row=1, column=1, columnspan=2, sticky="w", padx=(14, 0), pady=(2, 0))

    ttk.Label(general, text="输出格式", style="Card.TLabel").grid(
        row=2, column=0, sticky="w", pady=(14, 0))
    label_to_key = {label: key for key, label in FORMATS}
    key_to_label = {key: label for key, label in FORMATS}
    combo = ttk.Combobox(general, style="Card.TCombobox",
                         values=[label for _, label in FORMATS], state="readonly")
    combo.set(key_to_label.get(fmt.get(), FORMATS[0][1]))
    combo.grid(row=2, column=1, sticky="ew", pady=(14, 0))
    ttk.Label(general, text="转换会重编码：无损转 MP3 有音质损失，标签与封面自动保留",
              style="Hint.TLabel").grid(
        row=3, column=1, columnspan=2, sticky="w", padx=(14, 0), pady=(2, 0))

    # ---- switches card -----------------------------------------------------
    # Indicator and label are separate widgets on purpose: clicking the text
    # must NOT toggle the checkbox, only the box itself (mis-touch protection).
    card3 = tk.Frame(general, bg=CARD)
    card3.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(18, 0))
    label_kw = dict(bg=CARD, fg=TEXT, font=FONT)

    def switch_row(text: str, var, command=None) -> None:
        row = tk.Frame(card3, bg=CARD)
        row.pack(fill="x", pady=(0, 3))
        tk.Checkbutton(row, variable=var, command=command, bg=CARD,
                       activebackground=CARD, highlightthickness=0,
                       relief="flat", bd=0, padx=0, pady=0,
                       cursor="hand2").pack(side="left")
        tk.Label(row, text=text, **label_kw).pack(side="left", padx=(6, 0))

    switch_row("递归监控子文件夹", recursive)
    switch_row("转换成功后删除源文件", delete, command=lambda: confirm_delete_ncm(delete, root))
    switch_row("开机自动在后台运行", autostart)

    # ---- footer ------------------------------------------------------------
    hint = ("后台已在运行，保存后几秒内自动生效。"
            if running else "保存后立即在后台运行，无窗口、无托盘图标。")
    footer = ttk.Frame(root, style="Card.TFrame", padding=(10, 8, 20, 14))
    footer.pack(fill="x", padx=16, pady=(8, 12))
    ttk.Label(footer, text=hint, style="Hint.TLabel").pack(side="left")
    btns = ttk.Frame(footer, style="Card.TFrame")
    btns.pack(side="right")
    ttk.Button(btns, text="投喂 Token (๑´ㅂ`๑)", style="Link.TButton",
               command=lambda: show_feed_token(root)).pack(side="left", padx=(0, 4))
    ttk.Button(btns, text="取消", style="Ghost.TButton", command=root.destroy).pack(side="left", padx=(0, 8))

    def save() -> None:
        selected = combo.get()
        platforms = {}
        for key, (pdir, penabled) in platform_vars.items():
            platforms[key] = {
                "watch_dir": pdir.get().strip(),
                "enabled": bool(penabled.get()),
            }
        new_cfg = {
            "watch_dir": "",
            "platforms": platforms,
            "output_dir": output.get().strip(),
            "output_format": label_to_key.get(selected, "all"),
            "delete_source": bool(delete.get()),
            "recursive": bool(recursive.get()),
            "poll_interval": float(cfg.get("poll_interval", 2.0)),
            "stable_checks": int(cfg.get("stable_checks", 2)),
            "net_timeout": float(cfg.get("net_timeout", 5)),
            "autostart": bool(autostart.get()),
        }
        try:
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(
                json.dumps(new_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("保存失败", f"无法写入配置文件：\n{exc}")
            return
        saved["ok"] = True
        if not running:
            # First run: let the user know it is live and what to try next.
            _show_info(
                root,
                "已开始运行",
                "设置已保存，程序已经在后台开始监控。\n\n"
                "现在去音乐平台下载一首歌试试：几秒后，同目录（或你指定的输出目录）"
                "里就会出现转换好的音频。\n\n"
                "以后想改设置，再双击这个程序即可。",
            )
        root.destroy()

    ttk.Button(btns, text="保存并启动", style="Primary.TButton", command=save).pack(side="left")

    root.update_idletasks()
    # Exact centring: Tk's geometry() positions the CLIENT area, so the title
    # bar / borders must be compensated or the window sits a few px off.
    # -topmost must be applied before geometry, otherwise it resets the position.
    req_w, req_h = root.winfo_reqwidth(), root.winfo_reqheight()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()

    def _frame_metrics():
        import ctypes
        from ctypes import wintypes
        hwnd = int(root.wm_frame(), 16)
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return hwnd, rect

    outer_dw = outer_dh = 0
    try:
        _, rect = _frame_metrics()
        outer_dw = max(0, (rect.right - rect.left) - req_w)
        outer_dh = max(0, (rect.bottom - rect.top) - req_h)
    except Exception:
        pass

    outer_w, outer_h = req_w + outer_dw, req_h + outer_dh
    client_x = max(0, (sw - outer_w) // 2) + outer_dw // 2
    client_y = max(0, (sh - outer_h) // 2) + outer_dh
    root.attributes("-topmost", True)
    root.geometry(f"{req_w}x{req_h}+{client_x}+{client_y}")

    def recenter() -> None:
        """After mapping, measure the real frame and place it pixel-exact."""
        try:
            _, rect = _frame_metrics()
            w, h = rect.right - rect.left, rect.bottom - rect.top
            dx = root.winfo_x() - rect.left
            dy = root.winfo_y() - rect.top
            root.geometry(f"+{max(0, (sw - w) // 2) + dx}+{max(0, (sh - h) // 2) + dy}")
        except Exception:
            pass

    root.after(10, lambda: (_paint_caption(root), recenter()))
    root.after(400, lambda: root.attributes("-topmost", False))
    root.mainloop()
    return saved["ok"]


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("config.json")
    open_settings(path, {}, False)
