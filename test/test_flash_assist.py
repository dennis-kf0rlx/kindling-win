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


def test_a_portable_rufus_in_downloads_is_found(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "rufus-4.7.exe").write_bytes(b"MZ")
    monkeypatch.setattr(flash_assist, "_roots", lambda: [tmp_path])
    assert flash_assist.find_rufus() == tmp_path / "rufus-4.7.exe"


def test_the_newest_portable_build_wins(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "rufus-4.6.exe").write_bytes(b"MZ")
    (tmp_path / "rufus-4.9.exe").write_bytes(b"MZ")
    monkeypatch.setattr(flash_assist, "_roots", lambda: [tmp_path])
    assert flash_assist.find_rufus() == tmp_path / "rufus-4.9.exe"


def test_an_etcher_download_is_found(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "balenaEtcher-Setup-2.1.exe").write_bytes(b"MZ")
    monkeypatch.setattr(flash_assist, "_roots", lambda: [tmp_path])
    assert flash_assist.find_etcher() == tmp_path / "balenaEtcher-Setup-2.1.exe"


def test_a_chosen_file_becomes_a_writer(tmp_path: Path) -> None:
    rufus = tmp_path / "rufus-4.7.exe"
    rufus.write_bytes(b"MZ")
    writer = flash_assist.writer_from_path(rufus)
    assert writer.name == "Rufus" and writer.path == rufus

    etcher = tmp_path / "balenaEtcher-portable.exe"
    etcher.write_bytes(b"MZ")
    assert flash_assist.writer_from_path(etcher).name == "balenaEtcher"


def test_windows_launch_goes_through_the_shell(monkeypatch, tmp_path: Path) -> None:
    """Rufus needs admin: CreateProcess fails (WinError 740), the shell prompts."""
    exe = tmp_path / "rufus-4.7.exe"
    exe.write_bytes(b"MZ")
    image = tmp_path / "installer.img"
    image.write_bytes(b"x")
    calls: list[tuple] = []

    monkeypatch.setattr(flash_assist.sys, "platform", "win32")
    monkeypatch.setattr(flash_assist.os, "startfile",
                        lambda *args, **kwargs: calls.append(args), raising=False)
    flash_assist.launch(flash_assist.Writer("Rufus", exe, ""), image)
    assert calls, "os.startfile was not used"
    assert str(exe) in calls[0]
    assert "installer.img" in calls[0][-1]
