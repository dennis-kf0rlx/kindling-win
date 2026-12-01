"""Step 1: find an OPNsense download, or fetch one."""
from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, ttk

from kindling_core import acquire, releases

from .. import events
from ..widgets import fields
from .base import Page


class ImagePage(Page):
    title = "Step 1: the OPNsense image"
    subtitle = ("kindling starts from the official OPNsense image and adds your "
                "settings to a copy, so the download is never changed.")

    def build(self) -> None:
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        self.status = ttk.Label(body, text="", wraplength=680, justify="left")
        self.status.pack(anchor="w", pady=(0, 14))

        buttons = ttk.Frame(body)
        buttons.pack(anchor="w", pady=(0, 6))
        self.download_button = ttk.Button(
            buttons, text=f"Download OPNsense {releases.VERSION} (about 470 MB)",
            command=self.download)
        self.download_button.pack(side="left", padx=(0, 10))
        ttk.Button(buttons, text="Choose a file on this PC…",
                   command=self.choose).pack(side="left")

        self.note = ttk.Label(
            body, foreground="#57606a", wraplength=680, justify="left",
            text=("The download comes from opnsense.org's own package server "
                  "over HTTPS and is checked against OPNsense's published "
                  "SHA-256 before it is used. It is unpacked here, so 7-Zip is "
                  "not needed."))
        self.note.pack(anchor="w", pady=(10, 0))

        self.detail = ttk.Label(body, text="", foreground="#24292f",
                                wraplength=680, justify="left")
        self.detail.pack(anchor="w", pady=(16, 0))

        nav = ttk.Frame(self)
        nav.pack(fill="x", side="bottom")
        ttk.Button(nav, text="Back", command=lambda: self.go("start")).pack(
            side="left")
        self.next_button = ttk.Button(nav, text="Next: settings →",
                                      command=self.next)
        self.next_button.pack(side="right")

        self.image: Path | None = self.app.state.image
        self.refresh()

    # -- state ------------------------------------------------------------
    def on_show(self) -> None:
        self.image = self.app.state.image
        self.refresh()
        if self.image is None and not self.app.worker.busy:
            self.app.log.append(
                events.INFO,
                "Choose the image already on this PC, or let kindling download it.")

    def refresh(self) -> None:
        if self.image and self.image.is_file():
            megabytes = self.image.stat().st_size / (1 << 20)
            self.status.configure(text=f"Using: {self.image}")
            self.detail.configure(
                text=f"{megabytes:,.0f} MB on disk. This file is not changed; "
                     f"kindling writes installer.img next to it.")
            self.next_button.state(["!disabled"])
        else:
            self.status.configure(text="No OPNsense image chosen yet.")
            self.detail.configure(text="")
            self.next_button.state(["disabled"])

    # -- actions ----------------------------------------------------------
    def download(self) -> None:
        if self.app.worker.busy:
            return

        def job(ctx):
            return acquire.ensure_image(progress=ctx.progress,
                                        cancel=ctx.cancelled, notes=ctx.note)

        self.download_button.state(["disabled"])
        self.app.run_task(job, on_done=self._downloaded,
                          on_fail=self._failed, on_stop=self._stopped)

    def _downloaded(self, image: Path) -> None:
        self.download_button.state(["!disabled"])
        self.image = Path(image)
        self.app.state.image = self.image
        self.app.state.save()
        self.refresh()
        self.app.log.append(events.OK, "the image is ready")

    def _failed(self, message: str) -> None:
        self.download_button.state(["!disabled"])
        self.refresh()

    def _stopped(self) -> None:
        self.download_button.state(["!disabled"])
        self.app.log.append(events.WARN, "download stopped")

    def choose(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Choose the OPNsense disk image",
            filetypes=[("Disk image", "*.img"), ("All files", "*.*")])
        if not chosen:
            return
        path = Path(chosen)
        problem = releases.look_alike(path.name)
        if problem:
            self.app.log.append(events.FAIL, problem)
            return
        self.image = path
        self.app.state.image = path
        self.app.state.save()
        self.app.log.append(events.OK, f"using {path}")
        self.refresh()

    def next(self) -> None:
        if not self.image:
            return
        self.app.state.image = self.image
        self.app.state.save()
        self.go("settings")
