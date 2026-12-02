"""The last screen: what to do with the stick now."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import events
from .base import Page


class DonePage(Page):
    title = "Done"
    subtitle = "The stick is ready. Here is what happens next."

    def build(self) -> None:
        self.summary = ttk.Label(self, text="", justify="left", wraplength=560,
                                 font=("Consolas", 10))
        self.summary.pack(anchor="w", pady=(0, 14))

        ttk.Label(
            self, wraplength=760, justify="left", font=("Segoe UI", 11),
            text=("Start the firewall PC from the stick. It installs by itself "
                  "and switches off; then start it normally and open the "
                  "address above.")).pack(anchor="w", pady=(0, 12))

        self.remember_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            self, text="Remember these settings next time",
            variable=self.remember_var,
            command=self.remember_changed).pack(anchor="w", pady=(0, 10))

        ttk.Button(self, text="Read the guide (opens in your browser)",
                   command=self.open_guide).pack(anchor="w", pady=(0, 12))
        ttk.Label(self, wraplength=760, justify="left", foreground="#9a6700",
                  text=("Plain OPNsense, not hardened: change the root login "
                        "and run the updates first.")).pack(anchor="w")

        nav = self.nav = ttk.Frame(self.app.nav)
        
        ttk.Button(nav, text="Build another stick",
                   command=self.again).pack(side="left")
        ttk.Button(nav, text="Close", command=self.app.destroy).pack(side="right")

    def on_show(self) -> None:
        state = self.app.state
        self.remember_var.set(state.remember)
        lan = state.profile.get("lan", {}).get("ip", "—")
        lines = []
        if state.output:
            lines.append(f"{state.output.name}  (the file you wrote, in Downloads)")
        lines.append(f"Web interface: https://{lan}")
        lines.append("Login: root, password opnsense, until you change it")
        self.summary.configure(text="\n".join(lines))

    GUIDE = "https://github.com/dennis-kf0rlx/kindling-win#readme"

    def open_guide(self) -> None:
        import webbrowser

        webbrowser.open(self.GUIDE)

    def remember_changed(self) -> None:
        self.app.state.remember = bool(self.remember_var.get())
        self.app.state.save()
        self.app.log.append(
            events.OK if self.app.state.remember else events.INFO,
            "settings will be remembered" if self.app.state.remember
            else "settings will not be remembered")

    def again(self) -> None:
        self.app.reset_flow()
        self.go("start")
