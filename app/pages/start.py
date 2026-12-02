"""The first screen: three plain choices, no jargon."""
from __future__ import annotations

from tkinter import ttk

from kindling_core import builder as builder_mod
from kindling_core import releases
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

        ttk.Separator(box).pack(fill="x", pady=(4, 10))
        state = self.app.state
        # Existence is not enough: a finished kindling installer is a file too,
        # and blessing it here is how the wizard got talked into building from
        # its own output.
        chosen = state.image
        info = None
        if chosen and chosen.is_file():
            info = builder_mod.read_version(chosen)
        if chosen and chosen.is_file() and not info.installer and info.usable:
            text = f"✓  Ready to use: {chosen}"
        elif chosen and chosen.is_file():
            state.image = None
            state.save()
            text = ("✗  kindling cannot use the last file it was given. Choose "
                    "the original OPNsense .img on the next screen, or download "
                    "it there.")
        else:
            text = (f"No OPNsense image yet. kindling can download "
                    f"{releases.VERSION} ({releases.bz2_name()}, about 470 MB) "
                    f"for you on the next screen.")
        self.autowrap(ttk.Label(box, text=text, foreground="#24292f",
                                wraplength=560, justify="left")).pack(
            fill="x")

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
