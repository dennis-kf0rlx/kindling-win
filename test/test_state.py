"""Remembering settings between steps and between runs."""
from __future__ import annotations

from pathlib import Path

from app import state as state_mod


def test_default_output_never_overwrites(tmp_path: Path) -> None:
    image = tmp_path / "OPNsense.img"
    image.write_bytes(b"x")
    first = state_mod.default_output(image)
    assert first == tmp_path / "installer.img"
    first.write_bytes(b"built")
    second = state_mod.default_output(image)
    assert second == tmp_path / "installer-2.img"


def test_round_trip(tmp_path: Path) -> None:
    (tmp_path / "in.img").write_bytes(b"stock")
    wizard = state_mod.WizardState(image=tmp_path / "in.img",
                                   output=tmp_path / "out.img",
                                   last_hash="abc")
    wizard.profile["lan"]["ip"] = "10.0.0.1"
    wizard.save()

    loaded = state_mod.WizardState.load()
    assert loaded.image == tmp_path / "in.img"
    assert loaded.output == tmp_path / "out.img"
    assert loaded.last_hash == "abc"
    # settings are not remembered between runs
    assert loaded.profile["lan"]["ip"] == "192.168.1.1"


def test_missing_state_falls_back_to_defaults() -> None:
    loaded = state_mod.WizardState.load()
    assert loaded.profile["lan"]["ip"] == "192.168.1.1"
    assert loaded.image is None or loaded.image.is_file()


def test_state_file_lives_in_the_cache(tmp_path: Path) -> None:
    assert str(state_mod.state_file()).startswith(str(tmp_path))
