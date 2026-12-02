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


def test_settings_are_remembered_only_when_asked(tmp_path: Path) -> None:
    state_mod.forget()
    wizard = state_mod.WizardState(remember=True)
    wizard.profile = state_mod.default_profile()
    wizard.profile["lan"]["ip"] = "10.9.9.1"
    wizard.save()

    loaded = state_mod.WizardState.load()
    assert loaded.remember is True
    assert loaded.profile["lan"]["ip"] == "10.9.9.1"
    assert loaded.output is None
    state_mod.forget()


def test_unticking_remembers_forgets_the_file(tmp_path: Path) -> None:
    state_mod.forget()
    state_mod.WizardState(remember=True).save()
    assert state_mod.state_file().exists()
    state_mod.WizardState(remember=False).save()
    assert not state_mod.state_file().exists()


def test_a_new_window_starts_empty(tmp_path: Path) -> None:
    (tmp_path / "in.img").write_bytes(b"stock")
    wizard = state_mod.WizardState(image=tmp_path / "in.img",
                                   output=tmp_path / "out.img")
    wizard.profile["lan"]["ip"] = "10.0.0.1"
    wizard.save()

    loaded = state_mod.WizardState.load()
    assert loaded.image is None
    assert loaded.output is None
    assert loaded.profile["lan"]["ip"] == "192.168.1.1"


def test_saving_leaves_nothing_behind() -> None:
    state_mod.WizardState(image=Path("in.img")).save()
    assert not state_mod.state_file().exists()


def test_an_old_state_file_is_deleted_on_start() -> None:
    path = state_mod.state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"image": "C:/old.img"}', encoding="utf-8")
    state_mod.WizardState.load()
    assert not path.exists()


def test_state_file_lives_in_the_cache(tmp_path: Path) -> None:
    assert str(state_mod.state_file()).startswith(str(tmp_path))
