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
            "Switch the firewall PC off, plug the stick in, and switch it on.\n"
            "Start it from the stick - every PC says on screen or in its manual "
            "which key opens the boot menu.\n"
            "\n"
            "The install runs by itself and the PC switches off when it is done. "
            "Unplug the stick, start the PC normally, and open the address above "
            "in a browser.\n"
        )
        ttk.Label(self, text=steps, wraplength=760, justify="left",
                  font=("Segoe UI", 11)).pack(anchor="w", pady=(0, 14))

        ttk.Label(
            self, wraplength=760, justify="left", foreground="#9a6700",
            text=("It is a plain OPNsense with your addresses filled in, not a "
                  "hardened one: change the root login and run the updates "
                  "before you trust it with a real network.")).pack(anchor="w")

        nav = ttk.Frame(self)
        nav.pack(fill="x", side="bottom")
        ttk.Button(nav, text="Build another stick",
                   command=self.again).pack(side="left")
        ttk.Button(nav, text="Close", command=self.app.destroy).pack(side="right")

    def on_show(self) -> None:
        state = self.app.state
        lan = state.profile.get("lan", {}).get("ip", "—")
        lines = []
        if state.output:
            lines.append(f"{state.output.name}  (the file you wrote, in Downloads)")
        lines.append(f"Web interface: https://{lan}")
        lines.append("Login: root, password opnsense, until you change it")
        self.summary.configure(text="\n".join(lines))

    def again(self) -> None:
        self.app.reset_flow()
        self.go("start")
