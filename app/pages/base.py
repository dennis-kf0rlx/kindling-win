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
    def autowrap(self, label, margin: int = 8):
        """Wrap a paragraph to whatever width the window gives it.

        Fixed wraplength values were sized for the old 940px window; on a
        narrower one they run off the edge and the text is lost.
        """
        def resize(event):
            label.configure(wraplength=max(160, event.width - margin))

        label.bind("<Configure>", resize, add="+")
        return label

    def go(self, name: str) -> None:
        self.app.show(name)

    def log(self, level: str, text: str) -> None:
        self.app.log.append(level, text)
