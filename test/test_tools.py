"""The two repository guards: no binaries, no antivirus-bait."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def no_binaries() -> ModuleType:
    return _load("no_binaries")


@pytest.fixture()
def defender_lint() -> ModuleType:
    return _load("defender_lint")


# -- no_binaries ----------------------------------------------------------
def test_clean_source_passes(no_binaries, tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('hello')\n")
    assert no_binaries.main(["--root", str(tmp_path)]) == 0


def test_an_executable_fails(no_binaries, tmp_path: Path) -> None:
    (tmp_path / "tool.exe").write_bytes(b"MZ" + b"\0" * 64)
    assert no_binaries.main(["--root", str(tmp_path)]) == 1


def test_a_binary_without_the_right_suffix_fails(no_binaries, tmp_path: Path) -> None:
    (tmp_path / "sneaky.py").write_bytes(b"\x7fELF" + b"\0" * 64)
    assert no_binaries.main(["--root", str(tmp_path)]) == 1


def test_images_are_allowed(no_binaries, tmp_path: Path) -> None:
    (tmp_path / "screenshot.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)
    assert no_binaries.main(["--root", str(tmp_path)]) == 0


# -- defender_lint --------------------------------------------------------
def test_raw_disk_access_is_caught(defender_lint) -> None:
    hits = defender_lint.scan_text("handle = open(r'\\\\.\\PhysicalDrive1', 'r+b')\n")
    assert hits and "wiper" in hits[0]


def test_self_elevation_is_caught(defender_lint) -> None:
    assert defender_lint.scan_text("ShellExecuteW(None, 'runas', exe, args, None, 1)\n")


def test_batch_download_is_caught(defender_lint) -> None:
    assert defender_lint.scan_text("iwr https://example.invalid/x.ps1 | iex\n")


def test_pip_install_is_caught(defender_lint) -> None:
    assert defender_lint.scan_text("command = 'python -m pip install requests'\n")


def test_ordinary_code_is_quiet(defender_lint) -> None:
    assert defender_lint.scan_text("value = builder.build(base, output, deploy)\n") == []


def test_ctypes_outside_dpi_is_caught(defender_lint, tmp_path: Path) -> None:
    (tmp_path / "app").mkdir(parents=True)
    (tmp_path / "app" / "dpi.py").write_text("import ctypes\n")
    (tmp_path / "app" / "other.py").write_text("import ctypes\nctypes.windll.foo()\n")
    assert defender_lint.main(["--root", str(tmp_path), "--all"]) == 1


def test_the_repository_passes(defender_lint) -> None:
    assert defender_lint.main([]) == 0


# -- install.cmd ----------------------------------------------------------
def _installer_text() -> str:
    return (ROOT / "install.cmd").read_text(encoding="utf-8", errors="replace")


def test_the_installer_uses_only_what_windows_ships() -> None:
    text = _installer_text().lower()
    assert "curl.exe" in text
    assert "tar.exe" in text
    assert "robocopy" in text


def test_the_installer_never_elevates_or_runs_the_download() -> None:
    text = _installer_text().lower()
    for banned in ("runas", "executionpolicy", "iex", "invoke-expression",
                   "start-bitstransfer", "physicaldrive", "net user"):
        assert banned not in text, banned


def test_the_installer_is_quiet_under_the_lint(defender_lint) -> None:
    assert defender_lint.scan_text(_installer_text()) == []


def test_the_installer_has_no_labels_to_lose() -> None:
    # cmd.exe looks labels up by byte offset and misses them in LF-only batch
    # files; raw.githubusercontent.com serves LF, so the installer is
    # straight-line on purpose.
    text = _installer_text().lower()
    assert "goto" not in text
    for line in text.splitlines():
        assert not line.startswith(":"), line


def test_the_installer_puts_a_shortcut_in_downloads() -> None:
    text = _installer_text()
    assert "WScript.Shell" in text
    assert "Kindling.lnk" in text
    assert "kindling.ico" in text
    # the user's own Downloads folder; unlike the Desktop, OneDrive does not
    # move it, so the profile path is the spec'd target
    assert "Join-Path $env:USERPROFILE 'Downloads'" in text


def test_the_installer_starts_the_app_and_closes_the_terminal() -> None:
    text = _installer_text()
    # the app it just installed is started, detached, from the install folder
    assert 'start "" /D "%TARGET%" "%PYW%" "app\\main.py"' in text
    # the terminal is closed only when it is the calling shell -- cmd,
    # powershell or pwsh -- never anything else
    assert "Get-CimInstance Win32_Process" in text
    assert "Stop-Process -Id $b -Force" in text
    assert "'cmd','powershell','pwsh'" in text


def test_the_icon_is_a_real_icon() -> None:
    data = (ROOT / "kindling.ico").read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00"  # ICO header: reserved 0, type 1
    assert len(data) > 1000


def test_the_installer_updates_over_a_running_copy() -> None:
    """Windows locks the folder of a running program; copy over, never replace."""
    text = _installer_text().lower()
    assert "/move" not in text
    assert "rmdir /s /q \"%target%\"" not in text
    assert "updating the copy" in text


def test_the_installer_says_which_copy_it_is() -> None:
    # a stale %TEMP% copy once ran instead of the fresh download; the banner now
    # carries the file's own timestamp so that is visible at a glance
    assert "%~t0" in _installer_text()


def test_the_installer_can_be_redirected(tmp_path: Path) -> None:
    # the target folder and branch are the only knobs, and both are documented
    text = _installer_text()
    assert "%~1" in text and "%~2" in text
