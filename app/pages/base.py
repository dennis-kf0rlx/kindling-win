"""Common behaviour for the wizard pages."""
from __future__ import annotations

from tkinter import ttk


class Page(ttk.Frame):
    """A step.  Subclasses fill in `build()` and may react to `on_show()`."""

    title = ""
    subtitle = ""

    def __init__(self, master, app) -> None:
        super().__init__(master, padding=(20, 14))
        self.app = app
        self.build()

    # -- hooks ------------------------------------------------------------
    def build(self) -> None:  # pragma: no cover - overridden by every page
        raise NotImplementedError

    def on_show(self) -> None:
        pass

    def on_hide(self) -> None:
        pass

    # -- helpers ----------------------------------------------------------
    def go(self, name: str) -> None:
        self.app.show(name)

    def log(self, level: str, text: str) -> None:
        self.app.log.append(level, text)
