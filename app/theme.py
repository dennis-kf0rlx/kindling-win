"""The look: one palette and one set of ttk styles.

Kept apart from the pages so the window can be recoloured in one place. Nothing
here draws anything exotic — no OS compositor calls, no images, no ctypes — just
colours, fonts and a canvas gradient, so it behaves the same on every Windows
version and under `python app/main.py` on any other platform.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

FONT = "Segoe UI"
SIZE = 9

BG = "#f2f6fb"          # window
SURFACE = "#ffffff"     # cards, entries, the log
BORDER = "#d6e2f0"
TEXT = "#16202b"
MUTED = "#5b6b7c"
ACCENT = "#1f6feb"
ACCENT_DARK = "#123d6b"
ACCENT_LIGHT = "#3b82f6"
ACCENT_SOFT = "#e8f1fe"
OK = "#1a7f37"
WARN = "#9a6700"
FAIL = "#cf222e"
RED = "#e5342b"        # bright: "you cannot go on yet"
GREEN = "#1f9d43"      # bright: "this is ready"

HEADER_TOP = "#10345c"
HEADER_BOTTOM = "#2b7cd3"


def _rgb(colour: str) -> tuple[int, int, int]:
    colour = colour.lstrip("#")
    return int(colour[0:2], 16), int(colour[2:4], 16), int(colour[4:6], 16)


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in rgb)


def mix(first: str, second: str, fraction: float) -> str:
    """A colour `fraction` of the way from `first` to `second`."""
    a, b = _rgb(first), _rgb(second)
    return _hex(tuple(a[i] + (b[i] - a[i]) * fraction for i in range(3)))


def apply(root: tk.Misc) -> ttk.Style:
    """Theme the whole window. `clam` is the one built-in theme that takes
    colours on every platform, so the app looks the same everywhere."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:  # pragma: no cover - clam ships with Tk
        pass

    root.configure(background=BG)
    style.configure(".", background=BG, foreground=TEXT, font=(FONT, SIZE))
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Good.TLabel", background="#e8f7ee", foreground="#0f6b32",
                    font=(FONT, SIZE, "bold"), padding=(10, 8))
    style.configure("Warn.TLabel", background="#fff6e5", foreground="#8a5a00",
                    padding=(10, 8))
    style.configure("Fail.TLabel", background="#fdecec", foreground=FAIL,
                    padding=(10, 8))
    style.configure("Muted.TLabel", background=BG, foreground=MUTED)
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("Card.TLabel", background=SURFACE)
    style.configure("TButton", padding=(10, 4), background=SURFACE,
                    bordercolor=BORDER, focuscolor=ACCENT_SOFT, relief="flat")
    style.map("TButton",
              background=[("pressed", ACCENT_SOFT), ("active", "#f6faff")],
              bordercolor=[("focus", ACCENT), ("active", ACCENT_LIGHT)])
    style.configure("Accent.TButton", padding=(13, 5), background=ACCENT,
                    foreground="#ffffff", bordercolor=ACCENT, relief="flat")
    style.map("Accent.TButton",
              background=[("pressed", ACCENT_DARK), ("active", ACCENT_LIGHT)],
              bordercolor=[("pressed", ACCENT_DARK), ("active", ACCENT_LIGHT)],
              foreground=[("disabled", "#e8eef7")])
    style.configure("Blocked.TButton", padding=(13, 5), background=RED,
                    foreground="#ffffff", bordercolor=RED, relief="flat")
    style.map("Blocked.TButton",
              background=[("disabled", "#f7c9c5"), ("pressed", "#c02b23"),
                          ("active", "#f0554d")],
              bordercolor=[("disabled", "#f7c9c5"), ("active", "#f0554d")],
              # white on pale red is unreadable, so a blocked button keeps red
              # text: it reads as "not yet", not as "greyed out"
              foreground=[("disabled", "#a31c14")])
    style.configure("Ready.TButton", padding=(13, 5), background=GREEN,
                    foreground="#ffffff", bordercolor=GREEN, relief="flat")
    style.map("Ready.TButton",
              background=[("pressed", "#167a33"), ("active", "#2bb457")],
              bordercolor=[("active", "#2bb457")])
    style.configure("TEntry", padding=2, fieldbackground=SURFACE,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
    style.map("TEntry", bordercolor=[("focus", ACCENT)])
    style.configure("TCombobox", padding=2, fieldbackground=SURFACE,
                    background=SURFACE, bordercolor=BORDER, arrowcolor=MUTED)
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)],
              bordercolor=[("focus", ACCENT)])
    style.configure("TLabelframe", background=SURFACE, bordercolor=BORDER,
                    relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=SURFACE, foreground=ACCENT,
                    font=(FONT, 10, "bold"))
    style.configure("TCheckbutton", background=SURFACE)
    style.configure("TRadiobutton", background=SURFACE)
    style.configure("TSeparator", background=BORDER)
    style.configure("TProgressbar", troughcolor="#e5eefa", background=ACCENT,
                    bordercolor=ACCENT_SOFT, lightcolor=ACCENT,
                    darkcolor=ACCENT, thickness=6)
    style.configure("Vertical.TScrollbar", background=BORDER, troughcolor=BG,
                    arrowcolor=MUTED, bordercolor=BG)
    return style


class Header(tk.Canvas):
    """A soft blue band with the step's name on it.

    A canvas rather than a frame so the colour can fade top to bottom — the
    nearest thing to frosted glass Tk can do without asking the desktop
    compositor for a blur, which is Windows-version-specific and invisible in
    screenshots of a virtual machine anyway.
    """

    def __init__(self, master: tk.Misc, height: int = 78) -> None:
        super().__init__(master, height=height, highlightthickness=0,
                         borderwidth=0, background=HEADER_TOP)
        self._title = ""
        self._subtitle = ""
        self.bind("<Configure>", lambda _event: self._draw())

    def set_text(self, title: str, subtitle: str) -> None:
        if (title, subtitle) == (self._title, self._subtitle):
            return
        self._title, self._subtitle = title, subtitle
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 2)
        height = max(self.winfo_height(), 2)
        for y in range(height):
            self.create_line(0, y, width, y,
                             fill=mix(HEADER_TOP, HEADER_BOTTOM, y / (height - 1)),
                             tags="band")
        self.create_text(22, 25, text=self._title, anchor="w",
                         fill="#ffffff", font=(FONT, 15, "bold"))
        subtitle = self.create_text(22, 49, text=self._subtitle, anchor="w",
                                    fill="#d8e8fb", font=(FONT, SIZE),
                                    width=max(width - 44, 200))
        # a long subtitle wraps onto a second line; give the band the room
        box = self.bbox(subtitle)
        wanted = max(74, (box[3] if box else 64) + 12)
        if int(float(self.cget("height"))) != wanted:
            self.configure(height=wanted)
