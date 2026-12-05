"""What the window remembers between steps.

Nothing survives the window closing: every launch starts with no image, no
output and the default settings. A file left by an older version is deleted on
start rather than read.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Any

from kindling_core import acquire, releases
from kindling_core import profile as profile_mod


def state_file() -> Path:
    return acquire.cache_root() / "state.json"


def forget() -> None:
    """Throw away anything an older version wrote to disk."""
    for path in (state_file(),):
        try:
            path.unlink()
        except (OSError, ValueError):
            pass


def default_output(image: Path | None) -> Path:
    """Put the build next to the stock image, never overwriting a build.

    The name carries the moment of the build -- OPN-image-<stamp>.img -- so
    two builds side by side keep both; a name that is taken gets a counter.
    """
    folder = image.parent if image else Path.home() / "Downloads"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = folder / f"OPN-image-{stamp}.img"
    counter = 2
    while candidate.exists():
        candidate = folder / f"OPN-image-{stamp}-{counter}.img"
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

    @classmethod
    def load(cls) -> "WizardState":
        """A fresh wizard: no image, no output, default settings.

        The old `state.json` is removed if it is there, so a previous run
        cannot re-enter the flow halfway through, holding a file or an output
        path the person never chose this time.
        """
        forget()
        return cls()

    def save(self) -> None:
        """Kept for callers, deliberately writes nothing.

        Steps share one WizardState object, so nothing is lost inside a run by
        not writing it to disk; nothing should be carried over to the next one.
        """
        forget()

    def reset_profile(self) -> None:
        self.profile = default_profile()
