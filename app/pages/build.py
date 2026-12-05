"""Step 3: build installer.img, and watch it happen."""
from __future__ import annotations

import json
from pathlib import Path
from tkinter import messagebox, ttk

from kindling_core import acquire, builder
from kindling_core import profile as profile_mod

from .. import events, state as state_mod
from .base import Page


class BuildPage(Page):
    title = "Step 3: build the installer"
    subtitle = ("kindling copies the image, adds the one-boot installer and "
                "your settings, then checks every write.")

    def build(self) -> None:
        self.running = False
        self.finished = False
        self.result: builder.BuildResult | None = None
        self.overwrite = False
        self.built_from = ""

        self.checklist = ttk.Label(self, text="", justify="left",
                                   font=("Segoe UI", 10))
        self.checklist.pack(anchor="w", pady=(0, 12))

        self.headline = ttk.Label(self, text="Waiting to start…",
                                  font=("Segoe UI", 11, "bold"),
                                  wraplength=560, justify="left")
        self.headline.pack(anchor="w")
        self.detail = ttk.Label(self, text="", wraplength=760, justify="left",
                                foreground="#57606a")
        self.detail.pack(anchor="w", pady=(4, 0))

        nav = self.nav = ttk.Frame(self.app.nav)
        
        ttk.Button(nav, text="Back", command=self.back).pack(side="left")
        self.cancel_button = ttk.Button(nav, text="Stop", command=self.stop)
        self.cancel_button.pack(side="left", padx=(10, 0))
        self.folder_button = ttk.Button(nav, text="Open the folder",
                                        command=self.open_folder)
        self.folder_button.pack(side="left", padx=(10, 0))
        self.retry_button = ttk.Button(nav, text="Try again", command=self.start)
        self.next_button = ttk.Button(nav, text="Next: write the stick →",
                                      style="Blocked.TButton",
                                      command=lambda: self.go("flash"))
        self.next_button.pack(side="right")

    # -- lifecycle --------------------------------------------------------
    def on_show(self) -> None:
        self.refresh_checklist()
        if self.running:
            return
        if self.finished:
            if self.fingerprint() == self.built_from:
                return
            self.finished = False
            self.result = None
        if not self.app.state.image or not self.app.state.image.is_file():
            self.app.show("image")
            return
        if not self.app.state.output:
            self.app.state.output = state_mod.default_output(self.app.state.image)
        if self.app.state.output.exists() and not self.overwrite:
            replace = messagebox.askyesno(
                "Replace the old file?",
                f"{self.app.state.output.name} is already there.\n\n"
                f"Building again replaces it.")
            if not replace:
                self.app.pick_output()
                if not self.app.state.output:
                    return
            self.overwrite = True
        self.start()

    def refresh_checklist(self) -> None:
        state = self.app.state
        image = state.image.name if state.image else "— none —"
        settings = state.profile.get("lan", {}).get("ip", "—")
        output = state.output.name if state.output else "OPN-image-<stamp>.img"
        self.checklist.configure(
            text=f"Image     : {image}\n"
                 f"Settings  : LAN {settings}\n"
                 f"Output    : {output}")

    def fingerprint(self) -> str:
        state = self.app.state
        return json.dumps([str(state.image), state.profile, str(state.output)],
                          sort_keys=True)

    # -- the job ----------------------------------------------------------
    def start(self) -> None:
        if self.running or self.app.worker.busy:
            return
        image = self.app.state.image
        if not image:
            return
        output = self.app.state.output or state_mod.default_output(image)
        self.app.state.output = output
        self.headline.configure(text="Working…")
        self.detail.configure(text="")
        self.retry_button.pack_forget()
        self.block_next()
        self.cancel_button.state(["!disabled"])
        self.running = True
        self.built_from = self.fingerprint()

        def job(ctx):
            deploy_path = acquire.cache_root() / "deploy.json"
            deploy_path.parent.mkdir(parents=True, exist_ok=True)
            profile_mod.dump(self.app.state.profile, deploy_path)
            return builder.build(image, output, deploy_path,
                                 overwrite=True,
                                 progress=ctx.progress,
                                 notes=ctx.note,
                                 cancel=ctx.cancelled)

        self.app.run_task(job, on_done=self.done, on_fail=self.failed,
                          on_stop=self.stopped)

    def done(self, result: builder.BuildResult) -> None:
        self.running = False
        self.finished = True
        self.result = result
        self.app.state.last_hash = result.sha256
        self.app.state.last_manifest = str(result.manifest or "")
        self.app.state.save()
        self.headline.configure(text=f"Ready: {result.output.name}")
        self.detail.configure(
            text=f"Saved in {result.output.parent}\n"
                 f"SHA-256 {result.sha256}\n\n"
                 f"The file is complete and checked. Next, write it to a USB stick.")
        self.cancel_button.state(["disabled"])
        self.allow_next()
        self.refresh_checklist()

    # -- the gate on the way forward ---------------------------------------
    def allow_next(self) -> None:
        self.next_button.configure(style="Ready.TButton")
        self.next_button.state(["!disabled"])

    def block_next(self) -> None:
        self.next_button.configure(style="Blocked.TButton")
        self.next_button.state(["disabled"])

    def failed(self, message: str) -> None:
        self.running = False
        self.headline.configure(text="The build did not finish")
        self.detail.configure(text=message)
        self.cancel_button.state(["disabled"])
        self.retry_button.pack(side="left", padx=(10, 0), before=self.folder_button)

    def stopped(self) -> None:
        self.running = False
        self.headline.configure(text="Stopped")
        self.detail.configure(text="Nothing was changed.")
        self.cancel_button.state(["disabled"])
        self.retry_button.pack(side="left", padx=(10, 0), before=self.folder_button)

    def stop(self) -> None:
        if self.running:
            self.app.worker.cancel()
            self.headline.configure(text="Stopping…")
            self.app.log.append(events.WARN, "stopping after this step")

    # -- buttons ----------------------------------------------------------
    def open_folder(self) -> None:
        target = self.app.state.output
        if target:
            from .. import flash_assist

            flash_assist.open_folder(Path(target))
        else:
            messagebox.showinfo("Nothing built yet",
                                "Build the image first; then this opens the folder.")

    def back(self) -> None:
        if self.running:
            self.stop()
        self.go("settings")
