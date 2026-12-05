"""Step 1: find an OPNsense download, or fetch one."""
from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, ttk

from kindling_core import acquire, releases
from kindling_core import builder as builder_mod
from ..state import default_output as state_mod_default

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

        self.status = self.autowrap(ttk.Label(body, text="", wraplength=560,
                                              justify="left"))
        self.status.pack(fill="x", pady=(0, 14))

        buttons = ttk.Frame(body)
        buttons.pack(anchor="w", pady=(0, 6))
        self.download_button = ttk.Button(
            buttons, text=f"Download OPNsense {releases.VERSION} (about 470 MB)",
            command=self.download)
        self.download_button.pack(side="left", padx=(0, 10))
        ttk.Button(buttons, text="Choose a file on this PC…",
                   command=self.choose).pack(side="left")

        self.note = self.autowrap(ttk.Label(
            body, foreground="#57606a", wraplength=560, justify="left",
            text=("The download comes from opnsense.org's own package server "
                  "over HTTPS and is checked against OPNsense's published "
                  "SHA-256 before it is used. It is unpacked here, so 7-Zip is "
                  "not needed.")))
        self.note.pack(fill="x", pady=(10, 0))

        self.detail = self.autowrap(ttk.Label(body, text="", wraplength=560,
                                              justify="left"))
        self.detail.pack(fill="x", pady=(16, 0))

        nav = self.nav = ttk.Frame(self.app.nav)
        
        ttk.Button(nav, text="Back", command=lambda: self.go("start")).pack(
            side="left")
        self.next_button = ttk.Button(nav, text="Next: settings →",
                                      style="Blocked.TButton",
                                      command=self.next)
        self.next_button.pack(side="right")

        self.image: Path | None = self.app.state.image
        self.picked_by_user = False
        self.announced = False
        self.refresh()

    # -- state ------------------------------------------------------------
    def on_show(self) -> None:
        self.image = self.app.state.image
        if self.image is not None and not self.picked_by_user:
            try:
                in_downloads = self.image.parent == acquire.download_dir()
            except OSError:
                in_downloads = False
            if in_downloads and not self.announced:
                self.announced = True
                self.app.log.append(events.OK, f"using {self.image.name} from Downloads")
        if self.image is None:
            found = self.find_in_downloads()
            if found is not None:
                self.image = found
                self.app.state.image = found
                self.app.state.save()
                self.app.log.append(events.OK, f"found {found.name} in Downloads")
        self.refresh()
        if self.image is None and not self.app.worker.busy:
            self.app.log.append(
                events.INFO,
                "nothing in Downloads yet: download the image, or choose a file")

    def find_in_downloads(self) -> Path | None:
        """An image already sitting in Downloads needs no download."""
        folder = acquire.download_dir()
        try:
            if not folder.is_dir():
                return None
        except OSError:
            return None
        named = folder / releases.img_name()
        if named.is_file():
            return named
        others = sorted(folder.glob("*.img"))
        if len(others) == 1:
            return others[0]
        if others:
            names = ", ".join(path.name for path in others[:3])
            self.app.log.append(
                events.INFO, f"{len(others)} disk images in Downloads ({names}); "
                             f"pick the right one with Choose a file")
        return None

    def refresh(self) -> None:
        if self.image and self.image.is_file():
            info = builder_mod.read_version(self.image)
            if info.installer or not info.usable:
                self.reject(self.image)
                return
            megabytes = self.image.stat().st_size / (1 << 20)
            self.status.configure(text=f"Using: {self.image}")
            self.allow_next()
            self.detail.configure(
                text=f"{megabytes:,.0f} MB on disk. This file is not changed; "
                     f"kindling writes OPN-image-<stamp>.img next to it.")
            self.show_version(self.image)
        else:
            self.status.configure(text="No OPNsense image chosen yet.")
            self.detail.configure(text="", style="TLabel")
            self.block_next()

    def reject(self, path: Path) -> None:
        """Forget a file kindling cannot build from, and say so.

        Keeping it selected is how the wizard ends up building from its own
        output: the name stays on screen, and the next screen trusts it.
        """
        self.image = None
        self.picked_by_user = False
        self.app.state.image = None
        self.app.state.save()
        self.status.configure(text="No OPNsense image chosen yet.")
        self.detail.configure(
            style="Fail.TLabel",
            text="✗  kindling cannot use this file. Choose the original "
                 "OPNsense .img, or press Download OPNsense above.")
        self.block_next()
        self.app.log.append(events.FAIL,
                            f"kindling cannot use {Path(path).name}")

    # -- the gate on the way forward ---------------------------------------
    def allow_next(self) -> None:
        self.next_button.configure(style="Ready.TButton")
        self.next_button.state(["!disabled"])

    def block_next(self) -> None:
        self.next_button.configure(style="Blocked.TButton")
        self.next_button.state(["disabled"])

    def show_version(self, image) -> None:
        """Say which OPNsense the chosen file is, and stop if it is not one."""
        info = builder_mod.read_version(image)
        megabytes = image.stat().st_size / (1 << 20)
        base = (f"{megabytes:,.0f} MB on disk. This file is not changed; "
                f"kindling writes OPN-image-<stamp>.img next to it.")
        if info.usable and info.version == releases.VERSION:
            self.detail.configure(
                style="Good.TLabel",
                text=f"✓  OPNsense {info.version} ({info.arch or '?'}) found — "
                     f"ready to build.\n{base}")
        elif info.usable:
            self.detail.configure(
                style="Warn.TLabel",
                text=f"⚠  OPNsense {info.version} ({info.arch or '?'}) — kindling "
                     f"is tested on {releases.VERSION}. This one may work, but it "
                     f"is untested; the image it makes is not the reference "
                     f"one.\n{base}")
        else:
            self.detail.configure(
                style="Fail.TLabel",
                text=f"✗  This does not look like an OPNsense disk image "
                     f"({info.error}). Pick the .img from the OPNsense 'vga' "
                     f"download.")
            self.block_next()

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
        self.picked_by_user = True
        self.app.state.image = self.image
        self.app.state.save()
        self.refresh()
        self.app.log.append(events.OK, "the image is ready")
        info = builder_mod.read_version(self.image)
        if info.usable:
            self.app.log.append(events.OK, f"OPNsense {info.version} ({info.arch or '?'})")

    def _failed(self, message: str) -> None:
        self.download_button.state(["!disabled"])
        self.refresh()

    def _stopped(self) -> None:
        self.download_button.state(["!disabled"])
        self.app.log.append(events.WARN, "download stopped")

    def choose(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Choose the OPNsense disk image",
            initialdir=str(acquire.download_dir()),
            filetypes=[("Disk image", "*.img"), ("All files", "*.*")])
        if not chosen:
            return
        path = Path(chosen)
        problem = releases.look_alike(path.name)
        if problem:
            self.app.log.append(events.FAIL, problem)
            self.reject(path)
            return
        info = builder_mod.read_version(path)
        if info.installer or not info.usable:
            self.reject(path)
            return
        self.image = path
        self.picked_by_user = True
        self.app.state.image = path
        self.app.state.save()
        self.app.log.append(events.OK, f"using {path}")
        level = events.OK if info.version == releases.VERSION else events.WARN
        self.app.log.append(level, f"OPNsense {info.version} ({info.arch or '?'})")
        self.refresh()
        self.ask_where_to_write()

    def ask_where_to_write(self) -> None:
        """Ask for the file name now, not when the build is about to start.

        Without this the build writes its default OPN-image name next to the
        image without ever asking; with it, the name and folder are the
        person's choice, settled before the settings screen.
        """
        if self.app.state.output:
            return
        if not self.app.pick_output():
            self.app.state.output = state_mod_default(self.image)
            self.app.log.append(
                events.INFO,
                f"writing {self.app.state.output.name} next to the image")

    def next(self) -> None:
        if not self.image:
            return
        self.app.state.image = self.image
        self.app.state.save()
        self.ask_where_to_write()
        self.go("settings")
