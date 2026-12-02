"""Step 2: the handful of settings the firewall needs.

The form only produces the same `deploy.json` the Linux flow uses, and it is
checked with the very code that will run on the firewall, so a bad address is
caught here rather than during the install.
"""
from __future__ import annotations

import ipaddress
from pathlib import Path
import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from kindling_core import profile as profile_mod

from .. import events
from ..widgets import fields
from .base import Page

SUBNETS = ("24", "23", "22", "21", "20", "16", "25", "26", "27", "28", "29",
           "30", "31", "32")


def suggested_range(address: str, subnet: str) -> tuple[str, str] | None:
    """The handed-out range for an address, or None if it does not parse.

    Kept a plain function so the arithmetic can be tested without a window.
    """
    try:
        network = ipaddress.IPv4Network(f"{address}/{subnet}", strict=False)
        host = ipaddress.IPv4Address(address)
    except ValueError:
        return None
    # Keep the address's own network part: 10.88.55.1/16 hands out
    # 10.88.55.100-199, not 10.88.0.100-199.
    base = int(host) & ~0xFF
    first, last = base + 100, base + 199
    top = int(network.broadcast_address) - 1
    if first > top:
        return None
    if last > top:
        last = top
    return str(ipaddress.IPv4Address(first)), str(ipaddress.IPv4Address(last))


class SettingsPage(Page):
    title = "Step 2: your network settings"
    subtitle = ("The only one you usually need is the LAN address: the "
                "firewall's own address on your network.")

    def build(self) -> None:
        self.dhcp_touched = False
        self._suggesting = False
        self.advanced_shown = False
        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        # one column when the window is narrow: two 300px cards would clip
        # their own labels, and the page scrolls anyway now that the buttons
        # sit outside it
        narrow = self.app.winfo_width() < 760
        if narrow:
            container.columnconfigure(1, weight=0, minsize=0)

        lan = ttk.LabelFrame(container, text="Your network (LAN)", padding=8)
        lan.grid(row=0, column=0, columnspan=2 if narrow else 1,
                 sticky="nw", padx=(0, 0 if narrow else 8))
        self.lan_ip = fields.Field(lan, "Firewall address", "e.g. 192.168.1.1",
                                   on_change=self.lan_changed)
        self.lan_ip.pack(fill="x")
        # Typing updates the range as you go; leaving the field or pressing
        # Enter also repairs a range that no longer fits the network (a saved
        # profile, or a paste that skipped a keystroke).
        self.lan_ip.entry.bind("<FocusOut>", self.repair_range)
        self.lan_ip.entry.bind("<Return>", self.repair_range)
        subnet_row = ttk.Frame(lan)
        subnet_row.pack(fill="x")
        ttk.Label(subnet_row, text="Subnet size").pack(side="left")
        self.lan_subnet = tk.StringVar(value="24")
        self.subnet_box = ttk.Combobox(subnet_row, textvariable=self.lan_subnet,
                                       values=SUBNETS, width=5, state="readonly")
        self.subnet_box.pack(side="left", padx=(8, 0))
        self.subnet_box.bind("<<ComboboxSelected>>", lambda _e: self.lan_changed())
        ttk.Label(subnet_row, text="24 is the usual choice",
                  foreground="#57606a").pack(side="left", padx=(10, 0))
        self.dhcp_start = fields.Field(lan, "First handed-out address", "",
                                       on_change=self.dhcp_edited)
        self.dhcp_start.pack(fill="x", pady=(8, 0))
        self.dhcp_end = fields.Field(lan, "Last handed-out address", "",
                                     on_change=self.dhcp_edited)
        self.dhcp_end.pack(fill="x")

        wan = ttk.LabelFrame(container, text="Internet connection (WAN)",
                             padding=8)
        wan.grid(row=1 if narrow else 0, column=0 if narrow else 1,
                 columnspan=2 if narrow else 1, sticky="nw",
                 padx=(0 if narrow else 8, 0),
                 pady=(12, 0) if narrow else (0, 0))
        self.wan_mode = fields.RadioRow(
            wan, "Address from provider",
            [("Automatic (usual)", "dhcp"), ("Fixed", "static")],
            "dhcp", on_change=self.wan_changed)
        self.wan_mode.pack(fill="x")
        self.wan_ip = fields.Field(wan, "Fixed address")
        self.wan_ip.pack(fill="x", pady=(6, 0))
        self.wan_gateway = fields.Field(wan, "Gateway")
        self.wan_gateway.pack(fill="x")
        self.wan_subnet = fields.Field(wan, "Subnet size", "", value="24",
                                       width=8)
        self.wan_subnet.pack(fill="x")

        names = ttk.LabelFrame(container, text="Name", padding=8)
        # the name card sits under the WAN card, so the form fits a short
        # window without the nav buttons falling below the fold
        names.grid(row=2 if narrow else 1, column=0 if narrow else 1,
                   columnspan=2 if narrow else 1, sticky="nw",
                   padx=(0 if narrow else 8, 0), pady=(12, 0))
        self.hostname = fields.Field(names, "Host name", 'e.g. "opnsense"')
        self.hostname.pack(fill="x")
        self.domain = fields.Field(names, "Domain", 'e.g. "internal"')
        self.domain.pack(fill="x")

        self.advanced_button = ttk.Button(
            container, text="Show advanced settings ▸",
            command=self.toggle_advanced)
        self.advanced_button.grid(row=3 if narrow else 2,
                                  column=0 if narrow else 1, sticky="w",
                                  padx=(0 if narrow else 8, 0), pady=(10, 0))

        saved = ttk.Frame(container)
        saved.grid(row=5 if narrow else 4, column=0, columnspan=2, sticky="w",
                   pady=(10, 0))
        ttk.Button(saved, text="Save these settings for later…",
                   command=self.save_settings).pack(side="left", padx=(0, 8))
        ttk.Button(saved, text="Load saved settings…",
                   command=self.load_settings).pack(side="left")

        self.advanced = ttk.LabelFrame(container, text="Advanced", padding=8)
        self.adv_disk = fields.Field(self.advanced, "Install onto disk",
                                     '"auto" is right unless the PC has more than one disk')
        self.adv_disk.pack(fill="x")
        self.adv_wan_port = fields.Field(self.advanced, "Internet port (WAN)",
                                         "e.g. igc0 — leave blank to let the installer choose")
        self.adv_wan_port.pack(fill="x")
        self.adv_lan_port = fields.Field(self.advanced, "Network port (LAN)",
                                         "e.g. igc1 — leave blank to let the installer choose")
        self.adv_lan_port.pack(fill="x")
        self.adv_key = fields.Field(self.advanced, "SSH public key",
                                    "optional: one line starting with ssh-ed25519 or ssh-rsa")
        self.adv_key.pack(fill="x")
        self.adv_hash = fields.Field(self.advanced, "Root password hash",
                                     "optional: a bcrypt hash ($2y$10$...) for the root login")
        self.adv_hash.pack(fill="x")
        self.adv_shutdown = fields.RadioRow(
            self.advanced, "When the install finishes",
            [("Switch off (usual)", "halt"), ("Restart", "reboot")], "halt")
        self.adv_shutdown.pack(fill="x")

        self.message = self.autowrap(ttk.Label(self, text="", wraplength=560,
                                               justify="left"))
        self.message.pack(fill="x", pady=(10, 0))

        nav = self.nav = ttk.Frame(self.app.nav)
        
        ttk.Button(nav, text="Back", command=lambda: self.go("image")).pack(
            side="left")
        ttk.Button(nav, text="Show the settings file…",
                   command=self.show_json).pack(side="left", padx=(10, 0))
        ttk.Button(nav, text="Reset to defaults",
                   command=self.reset_defaults).pack(side="left", padx=(10, 0))
        self.next_button = ttk.Button(nav, text="Next: build →",
                                      style="Blocked.TButton",
                                      command=self.next)
        self.next_button.pack(side="right")

    # -- show / load ------------------------------------------------------
    def on_show(self) -> None:
        self.load(self.app.state.profile)

    def load(self, profile: dict) -> None:
        lan = profile.get("lan") or {}
        wan = profile.get("wan") or {}
        system = profile.get("system") or {}
        interfaces = profile.get("interfaces") or {}
        self.lan_ip.set(str(lan.get("ip") or ""))
        self.lan_subnet.set(str(lan.get("subnet", 24)))
        self.dhcp_start.set(str(lan.get("dhcp_start") or ""))
        self.dhcp_end.set(str(lan.get("dhcp_end") or ""))
        self.wan_mode.set(str(wan.get("mode", "dhcp")))
        self.wan_ip.set(str(wan.get("ip") or ""))
        self.wan_gateway.set(str(wan.get("gateway") or ""))
        self.wan_subnet.set(str(wan.get("subnet", 24)))
        self.hostname.set(str(system.get("hostname") or "opnsense"))
        self.domain.set(str(system.get("domain") or "internal"))
        self.adv_disk.set(str(profile.get("target_disk") or "auto"))
        self.adv_wan_port.set(str(interfaces.get("wan") or ""))
        self.adv_lan_port.set(str(interfaces.get("lan") or ""))
        self.adv_key.set(str(system.get("ssh_pubkey") or ""))
        self.adv_hash.set(str(system.get("root_password_hash") or ""))
        self.adv_shutdown.set(str(profile.get("shutdown") or "halt"))
        # Suggest the range for this network, then put back a range the profile
        # really had (and remember that it was hand-made, so it is left alone).
        want_start, want_end = str(lan.get("dhcp_start") or ""), str(lan.get("dhcp_end") or "")
        self.dhcp_touched = False
        self.suggest_dhcp()
        if want_start or want_end:
            if (want_start, want_end) != (self.dhcp_start.get(), self.dhcp_end.get()):
                self.dhcp_start.set(want_start)
                self.dhcp_end.set(want_end)
                self.dhcp_touched = True
        # A saved profile can be inconsistent (an address from one network and
        # a range from another). That range was never hand-made for this
        # network, so replace it instead of trusting it.
        if (want_start or want_end) and not self.range_fits():
            self.dhcp_touched = False
            self.suggest_dhcp()
            self.app.log.append(
                events.INFO, "the saved handed-out range did not fit the saved "
                             "address, so kindling picked one that does")
        self.wan_changed()
        self.validate()

    # -- reactions --------------------------------------------------------
    def lan_changed(self) -> None:
        # The handed-out range follows the LAN address until the range itself
        # is edited by hand, so changing 192.168.77.1 to 192.168.50.1 does not
        # leave a range from the old network behind.
        if not self.dhcp_touched:
            self.suggest_dhcp()
        self.validate()

    def dhcp_edited(self) -> None:
        if not self._suggesting:
            self.dhcp_touched = True
        self.validate()

    def wan_changed(self) -> None:
        static = self.wan_mode.get() == "static"
        for widget in (self.wan_ip, self.wan_gateway, self.wan_subnet):
            widget.enable(static)
        self.validate()

    def range_fits(self) -> bool:
        """Is the handed-out range inside the network the address defines?"""
        try:
            network = ipaddress.IPv4Network(
                f"{self.lan_ip.get()}/{self.lan_subnet.get()}", strict=False)
            first = ipaddress.IPv4Address(self.dhcp_start.get())
            last = ipaddress.IPv4Address(self.dhcp_end.get())
        except ValueError:
            return False
        return first in network and last in network and first <= last

    def repair_range(self, _event=None) -> None:
        # Leaving the field is not an event worth narrating: the range visible
        # on screen is the whole story.
        if not self.range_fits():
            self.suggest_dhcp()
        self.validate()

    def suggest_dhcp(self) -> None:
        try:
            network = ipaddress.IPv4Network(
                f"{self.lan_ip.get()}/{self.lan_subnet.get()}", strict=False)
        except ValueError:
            return
        start = int(network.network_address) + 100
        end = int(network.network_address) + 199
        if start <= int(network.broadcast_address) - 1:
            self.dhcp_start.set(str(ipaddress.IPv4Address(start)))
            self.dhcp_end.set(str(ipaddress.IPv4Address(min(end, int(network.broadcast_address) - 1))))

    def toggle_advanced(self) -> None:
        self.advanced_shown = not self.advanced_shown
        if self.advanced_shown:
            self.advanced.grid(row=4 if narrow else 3, column=0, columnspan=2,
                           sticky="nw",
                               pady=(12, 0))
            self.advanced_button.configure(text="Hide advanced settings ▾")
        else:
            self.advanced.grid_remove()
            self.advanced_button.configure(text="Show advanced settings ▸")

    # -- the profile ------------------------------------------------------
    def collect(self) -> dict:
        def subnet(text: str, fallback: int = 24) -> int:
            try:
                value = int(str(text).strip())
            except ValueError:
                return fallback
            return value

        mode = self.wan_mode.get()
        wan = {"mode": mode, "ip": "", "subnet": subnet(self.wan_subnet.get()),
               "gateway": ""}
        if mode == "static":
            wan["ip"] = self.wan_ip.get()
            wan["gateway"] = self.wan_gateway.get()
        lan = {"ip": self.lan_ip.get(), "subnet": subnet(self.lan_subnet.get()),
               "dhcp_start": self.dhcp_start.get(),
               "dhcp_end": self.dhcp_end.get()}
        system = {"hostname": self.hostname.get() or "opnsense",
                  "domain": self.domain.get() or "internal"}
        key = self.adv_key.get()
        if key:
            system["ssh_lan"] = True
            system["ssh_pubkey"] = key
        if self.adv_hash.get():
            system["root_password_hash"] = self.adv_hash.get()
        profile = {"target_disk": self.adv_disk.get() or "auto",
                   "shutdown": self.adv_shutdown.get(),
                   "wan": wan, "lan": lan, "system": system}
        interfaces = {}
        if self.adv_wan_port.get():
            interfaces["wan"] = self.adv_wan_port.get()
        if self.adv_lan_port.get():
            interfaces["lan"] = self.adv_lan_port.get()
        if interfaces:
            profile["interfaces"] = interfaces
        return profile

    # -- settings files ----------------------------------------------------
    def save_settings(self) -> None:
        """Write exactly what the build would use, so it can be reused."""
        try:
            profile = self.collect()
            profile_mod.check(profile)
        except profile_mod.ProfileError as exc:
            messagebox.showerror("These settings are not complete yet", str(exc))
            return
        path = filedialog.asksaveasfilename(
            title="Save these settings",
            initialdir=str(self.app.state.image.parent
                           if self.app.state.image else Path.home() / "Downloads"),
            initialfile="kindling-settings.json",
            defaultextension=".json",
            filetypes=[("Settings", "*.json")])
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(profile, indent=2) + "\n",
                                  encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Could not save", str(exc))
            return
        self.app.log.append(events.OK, f"saved the settings to {path}")

    def load_settings(self) -> None:
        path = filedialog.askopenfilename(
            title="Load saved settings",
            initialdir=str(Path.home() / "Downloads"),
            filetypes=[("Settings", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            profile = json.loads(Path(path).read_text(encoding="utf-8"))
            profile_mod.check(profile)
        except (OSError, ValueError, profile_mod.ProfileError) as exc:
            messagebox.showerror("That file cannot be used", str(exc))
            return
        self.app.state.profile = profile
        self.load(profile)
        self.app.log.append(events.OK, f"loaded the settings from {path}")

    def validate(self) -> bool:
        try:
            profile_mod.check(self.collect())
        except profile_mod.ProfileError as exc:
            self.message.configure(text=f"✓ almost — {exc}", foreground="#cf222e")
            self.block_next()
            return False
        except Exception as exc:  # noqa: BLE001 - the user gets the sentence
            self.message.configure(text=f"{exc}", foreground="#cf222e")
            self.block_next()
            return False
        self.message.configure(
            text="These settings are complete. Next, kindling builds the image.",
            foreground="#1a7f37")
        self.allow_next()
        return True

    # -- the gate on the way forward ---------------------------------------
    def allow_next(self) -> None:
        self.next_button.configure(style="Ready.TButton")
        self.next_button.state(["!disabled"])

    def block_next(self) -> None:
        self.next_button.configure(style="Blocked.TButton")
        self.next_button.state(["disabled"])

    def next(self) -> None:
        if not self.validate():
            return
        self.app.state.profile = self.collect()
        self.app.state.save()
        self.go("build")

    def reset_defaults(self) -> None:
        from ..state import default_profile

        profile = default_profile()
        self.load(profile)
        self.app.state.profile = profile
        self.app.state.save()
        self.app.log.append(events.OK, "settings back to the usual defaults")

    # -- raw editor -------------------------------------------------------
    def show_json(self) -> None:
        window = tk.Toplevel(self)
        window.title("Settings file (deploy.json)")
        window.geometry("640x520")
        text = tk.Text(window, wrap="none", font=("Consolas", 10))
        text.pack(fill="both", expand=True, padx=8, pady=8)
        text.insert("1.0", json.dumps(self.collect(), indent=2) + "\n")

        def apply() -> None:
            try:
                parsed = json.loads(text.get("1.0", "end"))
                profile_mod.check(parsed)
            except (ValueError, profile_mod.ProfileError) as exc:
                messagebox.showerror("That file has a problem", str(exc),
                                     parent=window)
                return
            self.app.state.profile = parsed
            self.app.state.save()
            self.load(parsed)
            self.app.log.append(events.OK, "settings taken from the file")
            window.destroy()

        row = ttk.Frame(window)
        row.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(row, text="Apply", command=apply).pack(side="right")
        ttk.Button(row, text="Cancel", command=window.destroy).pack(
            side="right", padx=(0, 8))
