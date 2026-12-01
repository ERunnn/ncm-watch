# -*- coding: utf-8 -*-
"""Settings window for ncm-watch (stdlib tkinter only, styled with ttk 'clam').

Layout: a left rail lists the six platforms with their live state, the right
pane holds the selected platform (or the general settings). Keeping the rail
means "which platforms are actually monitored" is answered without opening a
tab each.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

FORMATS = [
    ("all", "默认格式"),
    ("mp3", "统一转成 MP3"),
    ("flac", "统一转成 FLAC"),
    ("wav", "统一转成 WAV"),
    ("ogg", "统一转成 OGG"),
]
LABEL_TO_KEY = {label: key for key, label in FORMATS}
KEY_TO_LABEL = {key: label for key, label in FORMATS}

# ---- design tokens ---------------------------------------------------------
# Brand red (#FF0000, from the logo) stays the brand mark; interactive fills use
# a slightly deepened red so white label text clears 4.5:1 contrast.
BRAND = "#FF0000"
ACCENT = "#D32029"
ACCENT_HOVER = "#B71C26"
ACCENT_PRESSED = "#98161F"
ACCENT_SOFT = "#FCEDEE"
BG = "#F6F7F9"
SIDEBAR = "#F0F1F4"
SURFACE = "#FFFFFF"
BORDER = "#E4E6EA"
RULE = "#EDEEF1"
TEXT = "#1B1F24"
TEXT2 = "#4C545D"
MUTED = "#666D77"
SUCCESS = "#1E7A46"
DANGER = "#B3261E"
DOT_OFF = "#C6CBD2"
FONT_FAMILY = "Microsoft YaHei UI"
FONT = (FONT_FAMILY, 9)
LEVEL_COLORS = {"ok": SUCCESS, "empty": DOT_OFF, "off": DOT_OFF, "warn": DANGER}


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


def _round_fill(canvas, x1, y1, x2, y2, r, fill, tags=()) -> None:
    """Rounded rectangle built from four arcs + two bars (Canvas has none)."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    canvas.create_oval(x1, y1, x1 + 2 * r, y1 + 2 * r, fill=fill, outline="", tags=tags)
    canvas.create_oval(x2 - 2 * r, y1, x2, y1 + 2 * r, fill=fill, outline="", tags=tags)
    canvas.create_oval(x1, y2 - 2 * r, x1 + 2 * r, y2, fill=fill, outline="", tags=tags)
    canvas.create_oval(x2 - 2 * r, y2 - 2 * r, x2, y2, fill=fill, outline="", tags=tags)
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="", tags=tags)
    canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="", tags=tags)


class _CaptionButton:
    """A window button drawn inside the client area.

    The window has no system title bar (overrideredirect), so minimise /
    maximise / close are drawn by hand and live in the top-right of the
    content area, the way NetEase Cloud Music does it.
    """

    W, H = 32, 26

    def __init__(self, parent, kind: str, command, base_bg: str, base_fg: str,
                 hover_bg: str, hover_fg: str):
        import tkinter as tk

        self.kind = kind
        self.command = command
        self.base_bg = base_bg
        self.base_fg = base_fg
        self.hover_bg = hover_bg
        self.hover_fg = hover_fg
        self.canvas = tk.Canvas(parent, width=self.W, height=self.H, bg=base_bg,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack(side="left")
        self._draw(base_fg)
        self.canvas.bind("<Enter>", self._enter)
        self.canvas.bind("<Leave>", self._leave)
        self.canvas.bind("<Button-1>", self._click)

    def _draw(self, color: str) -> None:
        c = self.canvas
        c.delete("all")
        cx, cy = self.W // 2, self.H // 2
        if self.kind == "min":
            c.create_line(cx - 5, cy + 4, cx + 5, cy + 4, fill=color, width=1)
        elif self.kind == "max":
            c.create_rectangle(cx - 5, cy - 5, cx + 5, cy + 4, outline=color, width=1)
        elif self.kind == "restore":
            c.create_rectangle(cx - 2, cy - 6, cx + 6, cy + 2, outline=color, width=1)
            c.create_rectangle(cx - 6, cy - 2, cx + 2, cy + 6,
                               outline=color, width=1, fill=self.base_bg)
        else:  # close
            c.create_line(cx - 5, cy - 5, cx + 5, cy + 5, fill=color, width=1)
            c.create_line(cx + 5, cy - 5, cx - 5, cy + 5, fill=color, width=1)

    def _enter(self, _event) -> None:
        self.canvas.config(bg=self.hover_bg)
        self._draw(self.hover_fg)

    def _leave(self, _event) -> None:
        self.canvas.config(bg=self.base_bg)
        self._draw(self.base_fg)

    def _click(self, _event) -> None:
        self.command()


def _make_borderless(win) -> None:
    """Drop the system title bar and give the window its own shadow.

    overrideredirect removes every decoration, which also removes the DWM
    shadow; DwmExtendFrameIntoClientArea puts it back. Without it the window
    looks like a flat sticker on the desktop.
    """
    try:
        win.overrideredirect(True)
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()

        class MARGINS(ctypes.Structure):
            _fields_ = [("cxLeftWidth", ctypes.c_long),
                        ("cxRightWidth", ctypes.c_long),
                        ("cyTopHeight", ctypes.c_long),
                        ("cyBottomHeight", ctypes.c_long)]

        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(
            hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))

        # keep the window on the taskbar / alt-tab list
        GWL_EXSTYLE = -20
        WS_EX_APPWINDOW = 0x00040000
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                            style | WS_EX_APPWINDOW)

        # Windows 11 rounded corners (attribute 33); ignored on older builds
        try:
            pref = ctypes.c_int(2)  # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass
    except Exception:
        pass


def _clear_region(win) -> None:
    """Drop the rounded-corner region (used when the window is maximised)."""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        ctypes.windll.user32.SetWindowRgn(hwnd, 0, True)
    except Exception:
        pass


def _apply_rounded_region(win, radius: int = 12) -> None:
    """Round the window corners with a region.

    DWM's own rounded-corner attribute (33) only applies to windows that
    still have a caption or thick frame, which overrideredirect removes — so
    clip the corners ourselves. The straight edges keep their DWM shadow.
    """
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return
        region = ctypes.windll.gdi32.CreateRoundRectRgn(
            0, 0, width + 1, height + 1, radius * 2, radius * 2)
        ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
    except Exception:
        pass


def _start_window_drag(win, event=None) -> None:
    """Hand the drag over to Windows so the window moves smoothly."""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        ctypes.windll.user32.ReleaseCapture()
        ctypes.windll.user32.SendMessageW(hwnd, 0xA1, 0x2, 0)  # WM_NCLBUTTONDOWN
    except Exception:
        pass


class _Switch:
    """Canvas switch with off/on, hover, focus and disabled states."""

    def __init__(self, parent, variable, command=None, bg=SURFACE):
        import tkinter as tk

        self._w, self._h = 38, 22
        self._var = variable
        self._command = command
        self._hover = False
        self._focus = False
        self._enabled = True
        self.canvas = tk.Canvas(
            parent, width=self._w, height=self._h, bg=bg, bd=0,
            highlightthickness=0, cursor="hand2", takefocus=1,
        )
        self.canvas.bind("<Enter>", lambda _e: self._set_hover(True))
        self.canvas.bind("<Leave>", lambda _e: self._set_hover(False))
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<space>", self._key)
        self.canvas.bind("<Return>", self._key)
        self.canvas.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.canvas.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self._var.trace_add("write", lambda *_a: self._draw())
        self._draw()

    # -- geometry -----------------------------------------------------------
    def pack(self, **kw):
        return self.canvas.pack(**kw)

    def pack_forget(self):
        return self.canvas.pack_forget()

    def set_theme_bg(self, bg: str) -> None:
        self.canvas.configure(bg=bg)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.canvas.configure(cursor="hand2" if enabled else "arrow",
                              takefocus=1 if enabled else 0)
        self._draw()

    # -- events -------------------------------------------------------------
    def _click(self, _event=None):
        if not self._enabled:
            return
        self.canvas.focus_set()
        self._var.set(not bool(self._var.get()))
        if self._command:
            self._command()

    def _key(self, _event=None):
        self._click()
        return "break"

    def _set_hover(self, value: bool) -> None:
        self._hover = value
        self._draw()

    def _set_focus(self, value: bool) -> None:
        self._focus = value
        self._draw()

    # -- paint --------------------------------------------------------------
    def _draw(self) -> None:
        c = self.canvas
        c.delete("all")
        on = bool(self._var.get())
        w, h = self._w, self._h
        if not self._enabled:
            track, knob = "#E2E5E9", "#F6F7F9"
        elif on:
            track, knob = (ACCENT_HOVER if self._hover else ACCENT), "#FFFFFF"
        else:
            track, knob = ("#B4BAC2" if self._hover else "#C9CED6"), "#FFFFFF"

        if self._focus and self._enabled:
            _round_fill(c, 0, 0, w, h, h / 2, ACCENT)
            _round_fill(c, 2, 2, w - 2, h - 2, (h - 4) / 2, track)
        else:
            _round_fill(c, 1, 1, w - 1, h - 1, (h - 2) / 2, track)

        d = h - 6
        cy = h / 2
        x = (w - 3 - d) if on else 3
        c.create_oval(x, cy - d / 2, x + d, cy + d / 2, fill=knob, outline=knob)


class _NavRow:
    """Sidebar destination: platform name + live state (or a plain entry)."""

    def __init__(self, parent, title: str, on_click, with_status: bool = True):
        import tkinter as tk

        self._on_click = on_click
        self._selected = False
        self._hover = False
        self._level = "empty"
        self._widgets = []
        self.frame = tk.Frame(parent, bg=SIDEBAR, cursor="hand2")
        inner = tk.Frame(self.frame, bg=SIDEBAR, padx=10, pady=6)
        inner.pack(fill="x")
        self._widgets.append(inner)

        if with_status:
            dot = tk.Canvas(inner, width=10, height=10, bg=SIDEBAR, bd=0,
                            highlightthickness=0)
            dot.pack(side="left", padx=(0, 9))
            dot.create_oval(2, 2, 8, 8, fill=DOT_OFF, outline="")
            self._dot = dot
            self._widgets.append(dot)
        else:
            spacer = tk.Frame(inner, bg=SIDEBAR, width=10, height=1)
            spacer.pack(side="left", padx=(0, 9))
            self._dot = None
            self._widgets.append(spacer)

        self._name = tk.Label(inner, text=title, bg=SIDEBAR, fg=TEXT,
                              font=(FONT_FAMILY, 9), anchor="w")
        self._name.pack(side="left")
        self._widgets.append(self._name)
        self._status = None
        if with_status:
            self._status = tk.Label(inner, text="", bg=SIDEBAR, fg=MUTED,
                                    font=(FONT_FAMILY, 8), anchor="e")
            self._status.pack(side="right")
            self._widgets.append(self._status)

        for widget in [self.frame] + self._widgets:
            widget.bind("<Button-1>", self._click)
            widget.bind("<Enter>", lambda _e: self._set_hover(True))
            widget.bind("<Leave>", lambda _e: self._set_hover(False))

    def pack(self, **kw):
        return self.frame.pack(**kw)

    def set_state(self, text: str, level: str) -> None:
        self._level = level
        if self._status is not None:
            self._status.configure(text=text)
        if self._dot is not None:
            self._dot.delete("all")
            self._dot.create_oval(2, 2, 8, 8, fill=LEVEL_COLORS.get(level, DOT_OFF),
                                  outline="")
        self._paint()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self._paint()

    def _click(self, _event=None):
        self._on_click()

    def _set_hover(self, value: bool) -> None:
        self._hover = value
        self._paint()

    def _paint(self) -> None:
        if self._selected:
            bg = ACCENT_SOFT
        elif self._hover:
            bg = "#E6E8EC"
        else:
            bg = SIDEBAR
        for widget in [self.frame] + self._widgets:
            try:
                widget.configure(bg=bg)
            except Exception:
                pass
        if self._selected:
            self._name.configure(fg=ACCENT, font=(FONT_FAMILY, 9, "bold"))
        elif self._level == "off":
            self._name.configure(fg=TEXT2, font=(FONT_FAMILY, 9))
        else:
            self._name.configure(fg=TEXT, font=(FONT_FAMILY, 9))
        if self._status is not None:
            self._status.configure(
                fg=DANGER if self._level == "warn"
                else (SUCCESS if self._level == "ok" else MUTED))


def _modal(parent, title_text: str, body_text: str, buttons: list[tuple[str, str]]) -> int:
    """Own modal dialog (native messagebox cannot be centred over the parent).
    buttons: [(label, 'primary'|'ghost'), ...] laid out right-to-left.
    Returns the chosen index, or -1 when closed via the X / Esc."""
    import tkinter as tk
    from tkinter import ttk

    top = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    top.title("")
    top.configure(bg=SURFACE)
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
        tk.Label(top, text=title_text, bg=SURFACE, fg=TEXT,
                 font=(FONT_FAMILY, 11, "bold"),
                 anchor="w", justify="left").pack(fill="x", padx=22, pady=(16, 4))
    tk.Label(top, text=body_text, bg=SURFACE, fg=TEXT2, font=FONT,
             anchor="w", justify="left", wraplength=420,
             ).pack(fill="x", padx=22, pady=(0, 14))

    result = {"idx": -1}

    def choose(idx: int) -> None:
        result["idx"] = idx
        top.destroy()

    row = tk.Frame(top, bg=SURFACE)
    row.pack(fill="x", padx=22, pady=(0, 16))
    # right-most in reading order: the primary action sits at the far right
    order = sorted(range(len(buttons)),
                   key=lambda i: 0 if buttons[i][1] == "primary" else 1)
    for idx in order:
        text, kind = buttons[idx]
        ttk.Button(row, text=text, command=lambda i=idx: choose(i),
                   style="Primary.TButton" if kind == "primary" else "Ghost.TButton",
                   cursor="hand2").pack(side="right", padx=(8, 0))

    primary_idx = next((i for i, (_t, k) in enumerate(buttons) if k == "primary"), None)
    top.bind("<Escape>", lambda _e: choose(-1))
    if primary_idx is not None:
        top.bind("<Return>", lambda _e: choose(primary_idx))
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
        "注意：网易云客户端「下载管理」里的这首歌将无法识别、不能播放，"
        "只保留转换出来的音频文件。\n\n确定要开启吗？",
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
    win.configure(bg=SURFACE)
    win.resizable(False, False)
    win.transient(parent)
    try:
        win.grab_set()
    except tk.TclError:
        pass

    tk.Label(
        win,
        text="如果这个小工具帮到了你，\n欢迎投喂作者一个 Token 续续命 (๑•̀ㅂ•́)و✧",
        bg=SURFACE, fg=TEXT, font=FONT, justify="center",
    ).pack(padx=26, pady=(18, 14))

    row = tk.Frame(win, bg=SURFACE)
    row.pack(padx=20)
    kept = []  # keep PhotoImage refs alive
    for img_name, label, kao in (
        ("qr_wechat.png", "微信", "(๑´ㅂ`๑)"),
        ("qr_alipay.png", "支付宝", "(≧▽≦)"),
    ):
        col = tk.Frame(row, bg=SURFACE)
        col.pack(side="left", padx=14)
        path = _asset_file(img_name)
        if path is not None:
            try:
                photo = tk.PhotoImage(file=str(path))
                kept.append(photo)
                tk.Label(col, image=photo, bg=SURFACE).pack()
            except tk.TclError:
                tk.Label(col, text="（二维码缺失）", bg=SURFACE, fg=MUTED).pack(pady=40)
        else:
            tk.Label(col, text="（二维码缺失）", bg=SURFACE, fg=MUTED).pack(pady=40)
        tk.Label(col, text=f"{label} {kao}", bg=SURFACE, fg=TEXT2, font=FONT).pack(pady=(8, 0))

    tk.Button(
        win, text="谢谢老板 (*^▽^*)", command=win.destroy,
        bg=ACCENT, fg="white", activebackground=ACCENT_HOVER,
        activeforeground="white", relief="flat", bd=0,
        font=(FONT_FAMILY, 9, "bold"), cursor="hand2", padx=18, pady=8,
    ).pack(fill="x", padx=26, pady=(16, 18))

    win.bind("<Escape>", lambda _e: win.destroy())
    win.update_idletasks()
    _center_over(parent, win)
    _paint_caption(win)
    win.wait_window()


def _load_icon32():
    """32x32 png (base64, generated from assets/logo.png) for the title bar."""
    try:
        data = base64.b64decode(Path(__file__).with_name("assets").joinpath("icon32.b64").read_text("ascii"))
        import tkinter as tk
        return tk.PhotoImage(data=data)
    except Exception:
        return None


def _count_encrypted(folder: Path, suffixes: tuple[str, ...]) -> int:
    """Top-level files whose suffix is one of the platform's encrypted ones."""
    try:
        with os.scandir(folder) as entries:
            return sum(1 for e in entries
                       if e.is_file() and e.name.lower().endswith(suffixes))
    except OSError:
        return 0


def open_settings(config_path: Path, cfg: dict, running: bool) -> bool:
    """Modal settings dialog. Returns True only when the user clicked Save."""
    import tkinter as tk
    from tkinter import filedialog, ttk

    root = tk.Tk()
    root.title("")  # logo only: the title-bar text is intentionally empty
    root.configure(bg=BG)
    root.resizable(False, False)
    icon = _load_icon32()
    if icon is not None:
        root.iconphoto(True, icon)
    _make_borderless(root)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=BG, foreground=TEXT, font=FONT)
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("Field.TEntry", fieldbackground="white", foreground=TEXT,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                    insertcolor=ACCENT, padding=6, font=FONT)
    style.map("Field.TEntry",
              bordercolor=[("disabled", BORDER), ("focus", ACCENT)],
              fieldbackground=[("disabled", "#F4F5F7")],
              foreground=[("disabled", MUTED)])
    style.configure("Field.TCombobox", fieldbackground="white", background="#F1F2F4",
                    foreground=TEXT, bordercolor=BORDER, arrowcolor=TEXT2,
                    padding=6, font=FONT)
    style.map("Field.TCombobox",
              fieldbackground=[("readonly", "white"), ("disabled", "#F4F5F7")],
              foreground=[("disabled", MUTED)],
              bordercolor=[("disabled", BORDER), ("focus", ACCENT)])
    style.configure("Primary.TButton", background=ACCENT, foreground="white",
                    borderwidth=0, padding=(20, 8), font=(FONT_FAMILY, 9, "bold"))
    style.map("Primary.TButton",
              background=[("pressed", ACCENT_PRESSED), ("active", ACCENT_HOVER),
                          ("!active", ACCENT)],
              foreground=[("active", "white"), ("!active", "white")])
    style.configure("Ghost.TButton", background=SURFACE, foreground=TEXT,
                    bordercolor=BORDER, borderwidth=1, padding=(18, 7), font=FONT)
    style.map("Ghost.TButton",
              background=[("pressed", "#E9EBEF"), ("active", "#F1F2F4")],
              foreground=[("active", TEXT)],
              bordercolor=[("focus", ACCENT)])
    style.configure("Quiet.TButton", background="#EFF1F3", foreground=TEXT2,
                    borderwidth=0, padding=(12, 7), font=FONT)
    style.map("Quiet.TButton",
              background=[("pressed", "#DDE0E4"), ("active", "#E2E5E9")],
              foreground=[("active", TEXT), ("disabled", MUTED)])
    style.configure("Link.TButton", background=SIDEBAR, foreground=ACCENT,
                    borderwidth=0, padding=(4, 4), font=(FONT_FAMILY, 8))
    style.map("Link.TButton",
              background=[("active", SIDEBAR), ("pressed", SIDEBAR)],
              foreground=[("active", ACCENT_HOVER)])
    root.option_add("*TCombobox*Listbox.font", FONT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_SOFT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)

    # ---- state -------------------------------------------------------------
    saved = {"ok": False}
    fmt = tk.StringVar(value=cfg.get("output_format", "all"))
    delete = tk.BooleanVar(value=bool(cfg.get("delete_source", False)))
    recursive = tk.BooleanVar(value=bool(cfg.get("recursive", True)))
    autostart = tk.BooleanVar(value=bool(cfg.get("autostart", True)))

    try:
        from ncm_watch import PLATFORMS, PLATFORM_BY_KEY, normalize_platforms
    except Exception:
        PLATFORMS = []
        PLATFORM_BY_KEY = {}
        normalize_platforms = None
    saved_platforms = normalize_platforms(
        cfg.get("platforms"), cfg.get("watch_dir", ""), cfg.get("output_dir", "")) \
        if normalize_platforms else {}
    platform_vars: dict[str, tuple[tk.StringVar, tk.BooleanVar, tk.StringVar]] = {}

    # ---- shell -------------------------------------------------------------
    shell = tk.Frame(root, bg=BG)
    shell.pack(fill="both", expand=True)
    sidebar = tk.Frame(shell, bg=SIDEBAR, width=196)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)
    tk.Frame(shell, bg=BORDER, width=1).pack(side="left", fill="y")
    # sidebar brand
    brand = tk.Frame(sidebar, bg=SIDEBAR, padx=16, pady=13)
    brand.pack(fill="x")
    brand.bind("<Button-1>", lambda e: _start_window_drag(root, e))
    brand.bind("<Double-Button-1>", lambda _e: toggle_maximize())
    if icon is not None:
        logo = tk.Label(brand, image=icon, bg=SIDEBAR, cursor="hand2")
        logo.pack(side="left", padx=(0, 10))
        logo.bind("<Button-1>", lambda e: _start_window_drag(root, e))
        logo.bind("<Double-Button-1>", lambda _e: toggle_maximize())
    brand_text = tk.Frame(brand, bg=SIDEBAR)
    brand_text.pack(side="left")
    tk.Label(brand_text, text="ncm-watch", bg=SIDEBAR, fg=TEXT,
             font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(fill="x")
    tk.Label(brand_text, text="音乐自动转换工具", bg=SIDEBAR, fg=MUTED,
             font=(FONT_FAMILY, 8), anchor="w").pack(fill="x")

    content = tk.Frame(shell, bg=SURFACE)
    content.pack(side="left", fill="both", expand=True)

    # ---- window controls (no system title bar) ------------------------------
    # A slim strip at the top of the content pane carries the minimise /
    # maximise / close buttons, so the frame reads as one continuous surface.
    # Its height matches the brand block on the left, so the controls sit on
    # the same line as the logo — the way NetEase Cloud Music does it.
    root.update_idletasks()
    cap_h = max(_CaptionButton.H, brand.winfo_reqheight())
    capbar = tk.Frame(content, bg=SURFACE, height=cap_h)
    capbar.pack(fill="x", side="top")
    capbar.pack_propagate(False)

    winstate = {"max": False, "geom": ""}

    def toggle_maximize() -> None:
        if winstate["max"]:
            root.geometry(winstate["geom"])
            winstate["max"] = False
            root.after(60, lambda: _apply_rounded_region(root))
        else:
            winstate["geom"] = root.geometry()
            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            root.geometry(f"{sw}x{sh - 40}+0+0")
            winstate["max"] = True
            # a maximised window should not keep the rounded corners
            root.after(60, lambda: _clear_region(root))

    def close_window() -> None:
        saved["ok"] = False
        root.destroy()

    cap_title = tk.Label(capbar, text="", bg=SURFACE, fg=TEXT,
                         font=(FONT_FAMILY, 13, "bold"), anchor="w")
    cap_title.pack(side="left", padx=(24, 0))
    cap_sub = tk.Label(capbar, text="", bg=SURFACE, fg=MUTED,
                       font=(FONT_FAMILY, 8), anchor="w")
    cap_sub.pack(side="left", padx=(12, 0))

    winctl = tk.Frame(capbar, bg=SURFACE)
    winctl.pack(side="right")
    _CaptionButton(winctl, "min", root.iconify, SURFACE, TEXT2, "#EDEFF2", TEXT)
    _CaptionButton(winctl, "max", toggle_maximize, SURFACE, TEXT2, "#EDEFF2", TEXT)
    _CaptionButton(winctl, "close", close_window, SURFACE, TEXT2, "#D32029", "#FFFFFF")

    # the empty part of the strip acts as the title bar: drag to move,
    # double click to maximise
    capbar.bind("<Button-1>", lambda e: _start_window_drag(root, e))
    capbar.bind("<Double-Button-1>", lambda _e: toggle_maximize())
    for child in winctl.winfo_children():
        child.bind("<Double-Button-1>", lambda _e: toggle_maximize())

    tk.Label(sidebar, text="监控平台", bg=SIDEBAR, fg=MUTED,
             font=(FONT_FAMILY, 8), anchor="w").pack(fill="x", padx=18, pady=(4, 3))

    nav: dict[str, _NavRow] = {}
    for platform in PLATFORMS:
        key = platform["key"]
        entry = saved_platforms.get(key, {"watch_dir": "", "enabled": True})
        pdir = tk.StringVar(value=entry.get("watch_dir", ""))
        penabled = tk.BooleanVar(value=bool(entry.get("enabled", True)))
        pout = tk.StringVar(value=entry.get("output_dir", ""))
        platform_vars[key] = (pdir, penabled, pout)

    # ---- content pages -----------------------------------------------------
    pages = tk.Frame(content, bg=SURFACE)
    pages.grid_rowconfigure(0, weight=1)
    pages.grid_columnconfigure(0, weight=1)

    page_widgets: dict[str, dict] = {}

    def page_head(page, title: str, subtitle: str):
        """标题已经搬到窗口顶栏，这里只留一个占位容器。"""
        head = tk.Frame(page, bg=SURFACE)
        head.pack(fill="x")
        return head

    def rule(parent, pady=(0, 0)):
        tk.Frame(parent, bg=RULE, height=1).pack(fill="x", pady=pady)

    def build_platform_page(platform: dict) -> None:
        key, name, suffixes = platform["key"], platform["name"], platform["suffixes"]
        pdir, penabled, pout = platform_vars[key]
        page = tk.Frame(pages, bg=SURFACE, padx=24, pady=18)
        page.grid(row=0, column=0, sticky="nsew")

        page_head(page, name, f"支持 {len(suffixes)} 种加密格式")

        tk.Label(page, text="下载目录", bg=SURFACE, fg=TEXT2, font=FONT,
                 anchor="w").pack(fill="x", pady=(20, 6))
        row = tk.Frame(page, bg=SURFACE)
        row.pack(fill="x")
        entry = ttk.Entry(row, textvariable=pdir, style="Field.TEntry")
        entry.pack(side="left", fill="x", expand=True)
        browse = ttk.Button(row, text="浏览…", style="Quiet.TButton",
                            command=lambda: browse_for(pdir, f"选择{name}下载目录"))
        browse.pack(side="left", padx=(8, 0))
        auto = ttk.Button(row, text="自动识别", style="Quiet.TButton",
                          command=lambda: autodetect(pdir, key, name))
        auto.pack(side="left", padx=(6, 0))

        status = tk.Label(page, text="", bg=SURFACE, fg=MUTED,
                          font=(FONT_FAMILY, 8), anchor="w")
        status.pack(fill="x", pady=(7, 0))

        tk.Label(page, text="输出目录", bg=SURFACE, fg=TEXT2, font=FONT,
                 anchor="w").pack(fill="x", pady=(18, 6))
        out_row = tk.Frame(page, bg=SURFACE)
        out_row.pack(fill="x")
        out_entry = ttk.Entry(out_row, textvariable=pout, style="Field.TEntry")
        out_entry.pack(side="left", fill="x", expand=True)
        out_browse = ttk.Button(out_row, text="浏览…", style="Quiet.TButton",
                                command=lambda: browse_for(pout, f"选择{name}输出目录"))
        out_browse.pack(side="left", padx=(8, 0))
        tk.Label(page, text="留空则输出到上面的监控目录（和源文件放在一起）",
                 bg=SURFACE, fg=MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(
            fill="x", pady=(5, 0))

        toggle = tk.Frame(page, bg=SURFACE)
        toggle.pack(side="bottom", fill="x", pady=(16, 0))
        tk.Label(toggle, text="监控这个平台", bg=SURFACE, fg=TEXT2,
                 font=FONT).pack(side="left")
        switch = _Switch(toggle, penabled)
        switch.pack(side="left", padx=(10, 0))

        formats = tk.Frame(page, bg=SURFACE)
        formats.pack(side="bottom", fill="x")
        rule(formats, pady=(0, 14))
        tk.Label(formats, text="加密格式", bg=SURFACE, fg=MUTED,
                 font=(FONT_FAMILY, 8), anchor="w").pack(fill="x")
        tk.Label(formats, text="  ".join(suffixes), bg=SURFACE, fg=TEXT2,
                 font=("Consolas", 8), anchor="w", justify="left",
                 wraplength=470).pack(fill="x", pady=(3, 0))


        page_widgets[key] = {
            "title": name, "subtitle": f"支持 {len(suffixes)} 种加密格式",
            "page": page, "entry": entry, "browse": browse, "auto": auto,
            "status": status, "switch": switch, "suffixes": suffixes,
            "out_entry": out_entry, "out_browse": out_browse,
        }
    def build_general_page() -> None:
        page = tk.Frame(pages, bg=SURFACE, padx=24, pady=18)
        page.grid(row=0, column=0, sticky="nsew")
        page_head(page, "通用设置", "输出格式与后台行为")

        tk.Label(page, text="输出格式", bg=SURFACE, fg=TEXT2, font=FONT,
                 anchor="w").pack(fill="x", pady=(16, 5))
        combo = ttk.Combobox(page, style="Field.TCombobox",
                             values=[label for _, label in FORMATS],
                             state="readonly", width=26)
        combo.set(KEY_TO_LABEL.get(fmt.get(), FORMATS[0][1]))
        combo.pack(fill="x")
        tk.Label(page, text="转换会重编码：无损转 MP3 有音质损失，标签与封面自动保留",
                 bg=SURFACE, fg=MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(
            fill="x", pady=(5, 0))

        bottom = tk.Frame(page, bg=SURFACE)
        bottom.pack(side="bottom", fill="x")
        rule(bottom, pady=(0, 10))
        tk.Label(bottom, text="后台行为", bg=SURFACE, fg=MUTED,
                 font=(FONT_FAMILY, 8), anchor="w").pack(fill="x", pady=(0, 8))

        def switch_row(title: str, hint: str, var, command=None) -> None:
            row = tk.Frame(bottom, bg=SURFACE)
            row.pack(fill="x", pady=(0, 7))
            sw = _Switch(row, var, command=command)
            sw.pack(side="left", padx=(0, 12))
            tk.Label(row, text=title, bg=SURFACE, fg=TEXT, font=FONT,
                     anchor="w").pack(side="left")
            tk.Label(row, text=hint, bg=SURFACE, fg=MUTED, font=(FONT_FAMILY, 8),
                     anchor="w").pack(side="left", padx=(10, 0))

        switch_row("递归监控子文件夹", "含子文件夹", recursive)
        switch_row("转换成功后删除源文件", "源文件将不再可用",
                   delete, command=lambda: confirm_delete_ncm(delete, root))
        switch_row("开机自动在后台运行", "登录 Windows 后静默启动", autostart)

        page_widgets["general"] = {"page": page, "combo": combo,
                                  "title": "通用设置",
                                  "subtitle": "输出格式与后台行为"}

    # ---- callbacks that need the widgets -----------------------------------
    current = {"key": None}

    def browse_for(var: tk.StringVar, title: str) -> None:
        start = var.get().strip() or str(Path.home())
        picked = filedialog.askdirectory(title=title, initialdir=start)
        if picked:
            var.set(picked)

    def guess_for(platform_key: str) -> str:
        try:
            from ncm_watch import guess_watch_dir
            found = guess_watch_dir(platform_key)
            return str(found) if found else ""
        except Exception:
            return ""

    def autodetect(var: tk.StringVar, key: str, name: str) -> None:
        found = guess_for(key)
        if found:
            var.set(found)
            return
        rel = "、".join(PLATFORM_BY_KEY[key]["candidates"][:3])
        _show_info(root, f"没找到{name}的下载目录",
                   f"已尝试常见位置：\n{rel}\n\n请用「浏览…」手动选择。")

    def select(key: str) -> None:
        changed = current["key"] != key
        current["key"] = key
        for nav_key, row in nav.items():
            row.set_selected(nav_key == key)
        widgets = page_widgets[key]
        widgets["page"].tkraise()
        cap_title.config(text=widgets.get("title", ""))
        cap_sub.config(text=widgets.get("subtitle", ""))
        if not changed:
            return
        entry = widgets.get("entry")
        if entry is not None and "disabled" not in entry.state():
            entry.focus_set()
        else:
            root.focus_set()

    def refresh_platform(key: str) -> None:
        _pdir, penabled, _pout = platform_vars[key]
        widgets = page_widgets.get(key)
        if widgets is None:
            return
        enabled = bool(penabled.get())
        raw = _pdir.get().strip()
        if not enabled:
            state, level = "已停用", "off"
            message, color = "已停用：不会扫描这个平台的下载目录。", MUTED
        elif not raw:
            state, level = "未设置", "empty"
            message, color = "还没有设置下载目录，这个平台暂不会被监控。", MUTED
        elif not Path(raw).is_dir():
            state, level = "目录不存在", "warn"
            message, color = "目录不存在，请重新选择，或点「自动识别」再试一次。", DANGER
        else:
            count = _count_encrypted(Path(raw), widgets["suffixes"])
            state, level = "已配置", "ok"
            if count:
                message, color = f"目录存在 · 找到 {count} 个加密音频文件", SUCCESS
            else:
                message, color = "目录存在 · 暂时还没有加密音频文件", MUTED

        widgets["status"].configure(text=message, fg=color)
        widgets["switch"].set_enabled(True)
        for name in ("entry", "browse", "auto", "out_entry", "out_browse"):
            widgets[name].state(["disabled"] if not enabled else ["!disabled"])
        nav[key].set_state(state, level)

    for platform in PLATFORMS:
        build_platform_page(platform)
    build_general_page()

    # ---- footer ------------------------------------------------------------
    footer = tk.Frame(content, bg=SURFACE)
    footer.pack(side="bottom", fill="x")
    tk.Frame(footer, bg=RULE, height=1).pack(fill="x")
    inner = tk.Frame(footer, bg=SURFACE, padx=24, pady=12)
    inner.pack(fill="x")
    btns = tk.Frame(inner, bg=SURFACE)
    btns.pack(side="right")
    ttk.Button(btns, text="取消", style="Ghost.TButton",
               command=root.destroy).pack(side="left", padx=(0, 8))
    hint = ("后台运行中 · 保存后几秒内自动生效"
            if running else "保存后立即在后台开始监控")
    tk.Label(inner, text=hint, bg=SURFACE, fg=MUTED, font=(FONT_FAMILY, 8),
             anchor="w").pack(side="left")

    # ---- save --------------------------------------------------------------
    def save() -> None:
        selected = page_widgets["general"]["combo"].get()
        platforms = {}
        for key, (pdir, penabled, pout) in platform_vars.items():
            platforms[key] = {
                "watch_dir": pdir.get().strip(),
                "output_dir": pout.get().strip(),
                "enabled": bool(penabled.get()),
            }
        new_cfg = {
            "watch_dir": "",
            "platforms": platforms,
            "output_format": LABEL_TO_KEY.get(selected, "all"),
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
            _show_info(root, "保存失败", f"无法写入配置文件：\n{exc}")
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

    ttk.Button(btns, text="保存设置" if running else "保存并启动",
               style="Primary.TButton", command=save).pack(side="left")

    pages.pack(fill="both", expand=True)

    # ---- nav rows ----------------------------------------------------------
    for platform in PLATFORMS:
        key = platform["key"]
        row = _NavRow(sidebar, platform["name"], lambda k=key: select(k))
        row.pack(fill="x", padx=8, pady=1)
        nav[key] = row
    tk.Frame(sidebar, bg=BORDER, height=1).pack(fill="x", padx=18, pady=8)
    general_row = _NavRow(sidebar, "通用设置", lambda: select("general"),
                          with_status=False)
    general_row.pack(fill="x", padx=8, pady=(0, 4))
    nav["general"] = general_row

    support = tk.Frame(sidebar, bg=SIDEBAR, padx=12, pady=10)
    support.pack(side="bottom", fill="x")
    ttk.Button(support, text="投喂 Token (๑´²`๑)", style="Link.TButton",
               command=lambda: show_feed_token(root)).pack(anchor="w")

    select("general" if not PLATFORMS else PLATFORMS[0]["key"])
    for key in platform_vars:
        platform_vars[key][0].trace_add(
            "write", lambda *_a, k=key: refresh_platform(k))
        platform_vars[key][1].trace_add(
            "write", lambda *_a, k=key: refresh_platform(k))
        platform_vars[key][2].trace_add(
            "write", lambda *_a, k=key: refresh_platform(k))
    for key in platform_vars:
        refresh_platform(key)

    root.bind("<Escape>", lambda _e: root.destroy())
    root.bind("<Control-s>", lambda _e: save())
    root.bind("<Control-S>", lambda _e: save())

    root.update_idletasks()
    # Exact centring: Tk's geometry() positions the CLIENT area, so the title
    # bar / borders must be compensated or the window sits a few px off.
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
    root.update_idletasks()
    _apply_rounded_region(root)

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
    try:
        cfg = json.loads(path.read_text("utf-8")) if path.is_file() else {}
    except (OSError, json.JSONDecodeError):
        cfg = {}
    open_settings(path, cfg, False)
