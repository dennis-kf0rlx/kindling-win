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


def suggested_image() -> Path | None:
    """The image already in the cache, if there is one."""
    candidate = acquire.download_dir() / releases.img_name()
    return candidate if candidate.is_file() else None


@dataclass
class WizardState:
    image: Path | None = None
    profile: dict[str, Any] = field(default_factory=profile_mod.defaults)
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
        if isinstance(raw.get("profile"), dict):
            state.profile = raw["profile"]
        if state.image is None or not state.image.is_file():
            state.image = suggested_image()
        return state

    def save(self) -> None:
        data = {
            "image": str(self.image) if self.image else "",
            "output": str(self.output) if self.output else "",
            "profile": self.profile,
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
        self.profile = profile_mod.defaults()
