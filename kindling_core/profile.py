"""Profile validation, using the very same code the firewall runs.

`assets/apply-deploy.py` is copied verbatim into the installer image and reads
`deploy.json` on the target.  Loading it here (instead of re-implementing the
checks) guarantees the builder refuses exactly the profiles the target would
refuse.

The file is imported by path because its name has a hyphen in it, which is not
a legal module name -- the upstream builder does the same thing.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).resolve().with_name("assets")
TARGET_VALIDATOR = ASSETS / "apply-deploy.py"


def _load_target_validator():
    spec = importlib.util.spec_from_file_location("_kindling_apply_deploy",
                                                  TARGET_VALIDATOR)
    if spec is None or spec.loader is None:  # pragma: no cover - defensive
        raise RuntimeError(f"cannot load {TARGET_VALIDATOR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_module = _load_target_validator()
ProfileError = _module.ProfileError
validate = _module.validate


def load(path: Path | str) -> dict[str, Any]:
    """Read a profile file and return the parsed dict (no validation)."""
    with open(path, encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ProfileError("profile must be a JSON object")
    return value


def check(profile: dict[str, Any]) -> None:
    """Validate a profile dict, raising ProfileError with a readable message."""
    validate(profile)


def dump(profile: dict[str, Any], path: Path | str) -> None:
    """Write a profile to disk the way the builder expects to find it."""
    text = json.dumps(profile, indent=2) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def defaults() -> dict[str, Any]:
    """The sample profile shipped with the project."""
    return load(ASSETS / "deploy.json")
