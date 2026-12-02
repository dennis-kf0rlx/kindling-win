"""Step 4: write the image to a stick, with Rufus."""
from __future__ import annotations

import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from .. import events, flash_assist
from .base import Page

STEPS = (
    "1.  Plug the USB stick in. Everything on it will be erased.\n"
    "2.  Pick the stick under Device and check the size is the one you just "
    "plugged in.\n"
    "3.  Click START, then OK twice. Rufus offers 'DD Image' mode — accept it."
)


class FlashPage(Page):
    title = "Step 4: write the stick"
    subtitle = ("kindling never touches the stick itself. Rufus is signed and "
                "well known, and one wrong click here erases the wrong disk.")

    def build(self) -> None:
        self.banner = self.autowrap(ttk.Label(self, text="", style="Good.TLabel",
                                              justify="left"))
        self.banner.pack(fill="x", pady=(0, 12))

        ttk.Label(self, text="The image is already selected when Rufus opens.",
                  foreground="#5b6b7c").pack(anchor="w", pady=(0, 6))
        self.steps = self.autowrap(ttk.Label(self, text=STEPS, justify="left",
                                             wraplength=560))
        self.steps.pack(fill="x")

        self.launch_box = ttk.Frame(self)
        self.launch_box.pack(fill="x", pady=(14, 0))

        nav = self.nav = ttk.Frame(self.app.nav)
        ttk.Button(nav, text="Back", command=self.back).pack(side="left")
        ttk.Button(nav, text="Open the folder",
                   command=self.open_folder).pack(side="left", padx=(8, 0))
        ttk.Button(nav, text="Copy steps",
                   command=self.copy_steps).pack(side="left", padx=(8, 0))
        ttk.Button(nav, text="Choose Rufus…",
                   command=self.choose_writer).pack(side="left", padx=(8, 0))
        ttk.Button(nav, text="Done →", style="Accent.TButton",
                   command=lambda: self.go("done")).pack(side="right")

    # -- lifecycle --------------------------------------------------------
    def on_show(self) -> None:
        image = self.app.state.output
        if not image or not Path(image).is_file():
            if not self.app.pick_output():
                self.app.show("start")
                return
        self.refresh()

    def choose_writer(self) -> None:
        from tkinter import filedialog

        chosen = filedialog.askopenfilename(
            title="Choose Rufus",
            initialdir=str(flash_assist.downloads_hint()),
            filetypes=[("Program", "*.exe"), ("All files", "*.*")])
        if not chosen:
            return
        self.app.state.writer = chosen
        self.app.log.append(events.OK, f"using {Path(chosen).name}")
        self.refresh()
        # Choosing a writer and then having to press a second button is one
        # click too many: open the one that was just chosen.
        writer = flash_assist.writer_from_path(Path(chosen))
        if writer.path.is_file():
            self.launch(writer)

    def refresh(self) -> None:
        image = Path(self.app.state.output)
        for button in self.launch_box.winfo_children():
            button.destroy()
        writers = []
        chosen = Path(self.app.state.writer) if self.app.state.writer else None
        if chosen and chosen.is_file():
            writers.append(flash_assist.writer_from_path(chosen))
        writers += [w for w in flash_assist.find_writers()
                    if chosen is None or w.path != chosen]

        if writers:
            writer = writers[0]
            self.banner.configure(
                style="Good.TLabel",
                text=f"✓  {writer.name} found: opens with {image.name} "
                     f"already selected.")
            ttk.Button(self.launch_box,
                       text=f"Open {writer.name} with this image",
                       style="Ready.TButton",
                       command=lambda: self.launch(writer)).pack(anchor="w")
        else:
            self.banner.configure(
                style="Fail.TLabel",
                text="✗  Rufus is not installed. It is one signed .exe from "
                     "rufus.ie — download it, then use Choose Rufus… above.")
            ttk.Button(self.launch_box, text="Get Rufus (rufus.ie)",
                       style="Accent.TButton",
                       command=lambda: webbrowser.open(
                           flash_assist.RUFUS_URL)).pack(anchor="w")

    # -- actions ----------------------------------------------------------
    def launch(self, writer: flash_assist.Writer) -> None:
        image = Path(self.app.state.output)
        try:
            flash_assist.launch(writer, image)
        except (OSError, FileNotFoundError) as exc:
            self.app.log.append(events.FAIL, f"could not start {writer.name}: {exc}")
            messagebox.showerror("Could not start " + writer.name, str(exc))
            return
        self.app.log.append(events.INFO, f"opened {writer.name} with {image.name}")

    def open_folder(self) -> None:
        image = self.app.state.output
        if image:
            flash_assist.open_folder(Path(image))

    def copy_steps(self) -> None:
        image = Path(self.app.state.output)
        self.clipboard_clear()
        self.clipboard_append(flash_assist.instructions(image))
        self.app.log.append(events.OK, "the steps are on the clipboard")

    def back(self) -> None:
        self.go("build")
