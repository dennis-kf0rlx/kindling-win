"""Handing the image to Rufus, and the words the user reads."""
from __future__ import annotations

from pathlib import Path

import pytest

from app import flash_assist


def test_rufus_gets_the_image_flag() -> None:
    writer = flash_assist.Writer("Rufus", Path("C:/Program Files/Rufus/rufus.exe"), "")
    command = writer.command(Path("C:/builds/installer.img"))
    assert command[1] == "-i"
    assert command[2].endswith("installer.img")


def test_etcher_gets_the_path() -> None:
    writer = flash_assist.Writer("balenaEtcher", Path("C:/Etcher/balenaEtcher.exe"), "")
    assert writer.command(Path("C:/builds/installer.img"))[-1].endswith("installer.img")


def test_instructions_name_the_file(tmp_path: Path) -> None:
    image = tmp_path / "installer.img"
    text = flash_assist.instructions(image)
    assert str(image) in text
    assert "SELECT" in text
    assert "DD Image" in text
    assert "erased" in text


def test_launch_ignores_a_missing_program(tmp_path: Path) -> None:
    writer = flash_assist.Writer("Rufus", tmp_path / "nope.exe", "")
    with pytest.raises(FileNotFoundError):
        flash_assist.launch(writer, tmp_path / "installer.img")


def test_find_writers_returns_a_list() -> None:
    assert isinstance(flash_assist.find_writers(), list)
