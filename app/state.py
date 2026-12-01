"""What the window remembers between steps and between runs."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kindling_core import acquire, releases
from kindling_core import profile as profile_mod


def state_file() -> Path:
    return acquire.cache_root() / "state.json"


def _path_or_none(value: Any) -> Path | None:
    if not value:
        return None
    try:
        return Path(value)
    except (TypeError, ValueError):
        return None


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

    @classmethod
    def load(cls) -> "WizardState":
        try:
            raw = json.loads(state_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls(image=suggested_image())
        state = cls(
            image=_path_or_none(raw.get("image")),
            output=_path_or_none(raw.get("output")),
            last_hash=str(raw.get("last_hash") or ""),
            last_manifest=str(raw.get("last_manifest") or ""),
            writer=str(raw.get("writer") or ""),
        )
        # Settings are deliberately not remembered: every run starts from the
        # defaults, so nobody is greeted by an address they typed last month.
        if state.image is None or not state.image.is_file():
            state.image = suggested_image()
        return state

    def save(self) -> None:
        data = {
            "image": str(self.image) if self.image else "",
            "output": str(self.output) if self.output else "",
            "last_hash": self.last_hash,
            "last_manifest": self.last_manifest,
            "writer": self.writer,
        }
        path = state_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass  # remembering is a convenience, never a reason to fail

    def reset_profile(self) -> None:
        self.profile = default_profile()
