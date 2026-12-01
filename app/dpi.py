"""Make the window sharp on a high-DPI screen.

This is the only place in the app that touches ctypes, and it does nothing but
tell Windows this program can draw its own scaling.  `tools/defender_lint.py`
enforces that it stays that way.
"""
from __future__ import annotations

import ctypes
import sys


def enable(scale: float | None = None) -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # per-monitor aware
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
