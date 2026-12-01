"""Point the user at Rufus (or balenaEtcher) and hand it the image.

kindling-win deliberately does not write to the USB stick itself.  Opening a raw
disk device from an unsigned script is the kind of behaviour antivirus software
is built to stop, and getting it wrong erases the wrong disk.  Rufus is a
well-known, signed program that does this one job well, so the app finds it,
starts it with the image already selected, and shows the four clicks that
remain.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

RUFUS_URL = "https://rufus.ie/"


def downloads_hint() -> Path:
    """Where the user's browser put the download."""
    from kindling_core import acquire

    return acquire.download_dir()
ETCHER_URL = "https://etcher.balena.io/"


@dataclass(frozen=True)
class Writer:
    name: str
    path: Path
    hint: str

    def command(self, image: Path) -> list[str]:
        if self.name == "Rufus":
            # Rufus documents -i PATH / --iso=PATH as "select this image at
            # startup"; the device choice and the START click stay with the user.
            return [str(self.path), "-i", str(image)]
        return [str(self.path), str(image)]


def _roots() -> list[Path]:
    if sys.platform != "win32":
        return []
    roots = []
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        value = os.environ.get(variable)
        if value:
            roots.append(Path(value))
    roots.append(Path.home() / "Downloads")
    return roots


def _find(names: list[str], subdirs: list[str], patterns: tuple[str, ...] = ()) -> Path | None:
    for root in _roots():
        for subdir in subdirs:
            candidate = root / subdir
            if candidate.is_file():
                return candidate
        # Portable builds: the download keeps its version in the name
        # (rufus-4.7.exe) and lands in Downloads, not in Program Files.
        for pattern in patterns:
            matches = sorted(root.glob(pattern), reverse=True)
            if matches:
                return matches[0]
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_rufus() -> Path | None:
    return _find(["rufus.exe", "rufus"],
                 [r"Rufus\rufus.exe", r"Programs\Rufus\rufus.exe"],
                 ("rufus*.exe", "Rufus*/rufus*.exe"))


def find_etcher() -> Path | None:
    return _find(["balenaEtcher.exe", "balena-etcher"],
                 [r"balenaEtcher\balenaEtcher.exe",
                  r"Programs\balena-etcher\balenaEtcher.exe"],
                 ("balenaEtcher*.exe", "balena-etcher*.exe"))


def find_writers() -> list[Writer]:
    writers = []
    rufus = find_rufus()
    if rufus:
        writers.append(Writer("Rufus", rufus,
                              "Select the stick, make sure 'DD Image' mode is "
                              "offered, click START."))
    etcher = find_etcher()
    if etcher:
        writers.append(Writer("balenaEtcher", etcher,
                              "Click 'Flash from file', choose the image, pick "
                              "the stick, click Flash."))
    return writers


def writer_from_path(path: Path | str) -> Writer:
    """Treat a file the user picked as the writer they want to use."""
    path = Path(path)
    name = "balenaEtcher" if "etcher" in path.name.lower() else "Rufus"
    return Writer(name, path, "Pick the stick in the writer's own window.")


def launch(writer: Writer, image: Path) -> None:
    """Start the writer with the image pre-selected. Never waits for it.

    Rufus requires administrator rights for raw disk access, so it cannot be
    started with CreateProcess (that fails with WinError 740).  Handing the
    file to the shell instead lets Windows raise its own UAC prompt, which is
    the same prompt the user would get by double-clicking Rufus.
    """
    if not writer.path.is_file():
        raise FileNotFoundError(f"{writer.name} was not found at {writer.path}")
    command = writer.command(image)
    if sys.platform == "win32":
        arguments = " ".join(f'"{part}"' for part in command[1:])
        try:
            os.startfile(str(writer.path), "open", arguments)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1223:  # user said no to UAC
                raise PermissionError(
                    "Windows asked whether Rufus may make changes and the "
                    "answer was no. Try again and choose Yes - Rufus needs "
                    "that permission to write a stick.") from exc
            raise
        return
    subprocess.Popen(command, close_fds=True)


def open_folder(path: Path) -> None:
    folder = Path(path)
    if folder.is_file():
        folder = folder.parent
    if sys.platform == "win32":
        os.startfile(str(folder))  # noqa: S606 - the documented way on Windows
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])


def instructions(image: Path) -> str:
    return (
        "Writing the stick\n"
        "\n"
        "1. Plug the USB stick in. Everything on it will be erased.\n"
        "2. Open Rufus (https://rufus.ie/).\n"
        "3. Click SELECT and choose:\n"
        f"   {image}\n"
        "4. Under Device, pick the stick. Check the size matches the stick you\n"
        "   just plugged in.\n"
        "5. Click START, then OK twice. Rufus warns that the image is not an\n"
        "   ISO and offers 'DD Image' mode - accept that.\n"
        "\n"
        "balenaEtcher works too: Flash from file, choose the image, pick the\n"
        "stick, click Flash (https://etcher.balena.io/).\n"
    )
