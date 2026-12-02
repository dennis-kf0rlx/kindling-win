"""What the window remembers between steps -- and, only if asked, between runs.

Every launch starts empty. The last screen offers to remember the settings; if
that box is ticked the profile is written to state.json, and the next launch
pre-fills the form from it. The image is never remembered -- that file was
chosen in a session that has ended. Ticking is the only way anything
survives closing the window.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kindling_core import acquire, releases
from kindling_core import profile as profile_mod


def state_file() -> Path:
    return acquire.cache_root() / "state.json"


def _path_or_none(value):
    if not value:
        return None
    try:
        return Path(value)
    except (TypeError, ValueError):
        return None


def forget() -> None:
    """Throw away anything an older version wrote to disk."""
    for path in (state_file(),):
        try:
            path.unlink()
        except (OSError, ValueError):
            pass


def default_output(image: Path | None) -> Path:
    """Put installer.img next to the stock image, never overwriting a build."""
    folder = image.parent if image else Path.home() / "Downloads"
    candidate = folder / "installer.img"
    counter = 2
    while candidate.exists():
        candidate = folder / f"installer-{counter}.img"
        counter += 1
    return candidate


def default_profile() -> dict:
    """The settings the window starts from.

    OPNsense's own default LAN is 192.168.1.1 with DHCP 192.168.1.100-199,
    and that is also what most home routers use, so the screen starts where a
    person's network probably already is. The vendored assets/deploy.json is
    left untouched: it is the reference profile the image hash is checked
    against.
    """
    profile = profile_mod.defaults()
    profile["lan"] = {"ip": "192.168.1.1", "subnet": 24,
                      "dhcp_start": "192.168.1.100",
                      "dhcp_end": "192.168.1.199"}
    return profile


def suggested_image() -> Path | None:
    """The image already in the cache, if there is one."""
    candidate = acquire.download_dir() / releases.img_name()
    return candidate if candidate.is_file() else None


@dataclass
class WizardState:
    image: Path | None = None
    profile: dict[str, Any] = field(default_factory=default_profile)
    output: Path | None = None
    last_hash: str = ""
    last_manifest: str = ""
    writer: str = ""
    remember: bool = False

    @classmethod
    def load(cls) -> "WizardState":
        """A fresh wizard, unless the last run was told to remember it."""
        try:
            raw = json.loads(state_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            forget()
            return cls()
        if not raw.get("remember"):
            forget()
            return cls()
        state = cls(image=None, output=None, remember=True)
        settings = raw.get("profile") or {}
        if isinstance(settings, dict) and settings:
            state.profile = settings
        return state

    def save(self) -> None:
        """Write nothing unless the user asked to be remembered."""
        if not self.remember:
            forget()
            return
        data = {
            "remember": True,
            "profile": self.profile,
        }
        path = state_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass  # remembering is a convenience, never a reason to fail

    def reset_profile(self) -> None:
        self.profile = default_profile()
