"""Step 4: write the image to a stick, with Rufus or balenaEtcher."""
from __future__ import annotations

import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
import tkinter as tk

from .. import events, flash_assist
from .base import Page


class FlashPage(Page):
    title = "Step 4: write the stick"
    subtitle = ("kindling does not touch the USB stick itself. Rufus is the "
                "signed, well-known tool for that, and one wrong click here "
                "erases the wrong disk.")

    def build(self) -> None:
        self.instructions = tk.Text(self, height=13, wrap="word", relief="solid",
                                    borderwidth=1, padx=8, pady=6,
                                    state="disabled")
        self.instructions.pack(fill="x", pady=(0, 12))

        row = ttk.Frame(self)
        row.pack(fill="x")
        self.launch_buttons: list[ttk.Button] = []
        self.found_label = ttk.Label(row, text="", foreground="#57606a",
                                     wraplength=760, justify="left")
        self.found_label.pack(anchor="w", pady=(6, 0))

        tools = ttk.Frame(self)
        tools.pack(fill="x", pady=(12, 0))
        self.launch_box = ttk.Frame(tools)
        self.launch_box.pack(anchor="w")
        ttk.Button(tools, text="Open the folder",
                   command=self.open_folder).pack(anchor="w", pady=(8, 0))
        ttk.Button(tools, text="I already have Rufus — choose the file…",
                   command=self.choose_writer).pack(anchor="w", pady=(6, 0))
        links = ttk.Frame(tools)
        links.pack(anchor="w", pady=(8, 0))
        ttk.Button(links, text="Get Rufus (rufus.ie)",
                   command=lambda: webbrowser.open(flash_assist.RUFUS_URL)).pack(
            side="left", padx=(0, 10))
        ttk.Button(links, text="Get balenaEtcher",
                   command=lambda: webbrowser.open(flash_assist.ETCHER_URL)).pack(
            side="left")
        ttk.Button(links, text="Copy these steps",
                   command=self.copy_steps).pack(side="left", padx=(10, 0))

        nav = ttk.Frame(self)
        nav.pack(fill="x", side="bottom")
        ttk.Button(nav, text="Back", command=self.back).pack(side="left")
        ttk.Button(nav, text="Done →", style="Accent.TButton",
                   command=lambda: self.go("done")).pack(
            side="right")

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
            title="Choose Rufus or balenaEtcher",
            initialdir=str(flash_assist.downloads_hint()),
            filetypes=[("Program", "*.exe"), ("All files", "*.*")])
        if not chosen:
            return
        self.app.state.writer = chosen
        self.app.state.save()
        self.app.log.append(events.OK, f"using {Path(chosen).name}")
        self.refresh()

    def refresh(self) -> None:
        image = Path(self.app.state.output)
        self.set_text(flash_assist.instructions(image))
        for button in self.launch_buttons:
            button.destroy()
        self.launch_buttons = []
        writers = []
        chosen = Path(self.app.state.writer) if self.app.state.writer else None
        if chosen and chosen.is_file():
            writers.append(flash_assist.writer_from_path(chosen))
        writers += [w for w in flash_assist.find_writers()
                    if chosen is None or w.path != chosen]
        if writers:
            for writer in writers:
                button = ttk.Button(
                    self.launch_box, text=f"Open {writer.name} with this image",
                    command=lambda w=writer: self.launch(w))
                button.pack(anchor="w", pady=(0, 4))
                self.launch_buttons.append(button)
            self.found_label.configure(
                text="Found: " + ", ".join(w.name for w in writers) +
                     ". The app only opens it; picking the stick and pressing "
                     "START stays with you.")
        else:
            self.found_label.configure(
                text="Rufus is not installed on this PC. Get it from rufus.ie "
                     "(a small, signed download), then run it and choose the "
                     "image shown above.")

    def set_text(self, text: str) -> None:
        self.instructions.configure(state="normal")
        self.instructions.delete("1.0", "end")
        self.instructions.insert("1.0", text)
        self.instructions.configure(state="disabled")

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
