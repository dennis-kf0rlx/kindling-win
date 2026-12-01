"""The last screen: what to do with the stick now."""
from __future__ import annotations

from tkinter import ttk

from .base import Page


class DonePage(Page):
    title = "Done"
    subtitle = "The stick is ready. Here is what happens next."

    def build(self) -> None:
        self.summary = ttk.Label(self, text="", justify="left", wraplength=760,
                                 font=("Consolas", 10))
        self.summary.pack(anchor="w", pady=(0, 14))

        steps = (
            "1. Switch the firewall PC off, plug the stick in, and switch it on.\n"
            "2. At once, press the boot-menu key (usually F12, F11 or Esc) and "
            "choose the USB stick.\n"
            "3. The screen shows progress for under a minute; the PC switches "
            "itself off when it is finished.\n"
            "4. Unplug the stick and switch the PC on normally. OPNsense starts "
            "with your settings.\n"
            "5. Open a browser on a device plugged into the LAN side: "
            "https:// plus the address you chose.\n"
            "\n"
            "The box is a plain OPNsense with your addresses filled in, not a "
            "hardened one. Change the login, read the rules, and update it "
            "before you trust it with a real network."
        )
        ttk.Label(self, text=steps, wraplength=760, justify="left").pack(anchor="w")

        nav = ttk.Frame(self)
        nav.pack(fill="x", side="bottom")
        ttk.Button(nav, text="Build another stick",
                   command=self.again).pack(side="left")
        ttk.Button(nav, text="Close", command=self.app.destroy).pack(side="right")

    def on_show(self) -> None:
        state = self.app.state
        lines = []
        if state.output:
            lines.append(f"file    : {state.output}")
        if state.last_hash:
            lines.append(f"sha256  : {state.last_hash}")
        lan = state.profile.get("lan", {}).get("ip", "—")
        lines.append(f"LAN     : https://{lan}")
        self.summary.configure(text="\n".join(lines))

    def again(self) -> None:
        self.app.reset_flow()
        self.go("start")
