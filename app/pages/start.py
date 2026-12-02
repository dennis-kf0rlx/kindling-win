"""The first screen: three plain choices, no jargon."""
from __future__ import annotations

from tkinter import ttk

from ..widgets import fields
from .base import Page


class StartPage(Page):
    title = "Kindling"
    subtitle = ("Makes a USB stick that installs OPNsense and sets it up by itself.")

    def build(self) -> None:
        box = ttk.Frame(self)
        box.pack(fill="x", expand=False, pady=(6, 0))

        fields.heading(box, "What would you like to do?").pack(anchor="w",
                                                               pady=(0, 10))

        choices = (
            ("Build a USB stick",
             "Pick the OPNsense download, choose your network settings, and "
             "kindling makes the installer image for you.",
             self._build_new),
            ("I already have installer.img",
             "Skip the build and go straight to the instructions for writing "
             "the stick.",
             self._already_built),
            ("Check a file",
             "Look at a finished installer image and say whether it is complete.",
             self._check),
        )
        for index, (title, description, command) in enumerate(choices):
            row = ttk.Frame(box)
            row.pack(fill="x", pady=(0, 12))
            ttk.Button(row, text=title, width=26,
                       style="Accent.TButton" if index == 0 else "TButton",
                       command=command).pack(side="left", anchor="n")
            self.autowrap(ttk.Label(row, text=description, wraplength=380,
                                    justify="left",
                                    foreground="#57606a")).pack(
                side="left", padx=(14, 0), fill="x", expand=True)

    # -- choices ----------------------------------------------------------
    def _build_new(self) -> None:
        self.app.reset_flow()
        self.go("image")

    def _already_built(self) -> None:
        if not self.app.state.output or not self.app.state.output.is_file():
            self.app.pick_output()
        self.go("flash")

    def _check(self) -> None:
        self.app.check_file()
