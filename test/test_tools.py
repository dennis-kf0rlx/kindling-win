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


def test_the_installer_starts_the_app_and_never_kills_a_process() -> None:
    text = _installer_text()
    # the app it just installed is started, detached, from the install folder
    assert 'start "" /D "%TARGET%" "%PYW%" "app\\main.py"' in text
    # nothing is ever killed: a forced kill of the calling shell leaves a dead
    # tab, and explorer.exe must never be a target. The exit code does the
    # closing instead -- see test_the_installer_failure_keeps_the_window.
    low = text.lower()
    for banned in ("stop-process", "taskkill", "terminateprocess"):
        assert banned not in low, banned


def test_the_installer_failure_keeps_the_window_and_exit_codes() -> None:
    text = _installer_text()
    # the failure path is readable: a message, then a pause, then exit 1
    assert "if defined RC pause" in text
    assert 'if defined RC set "EXITCODE=1"' in text
    assert 'if not defined RC set "EXITCODE=0"' in text
    assert "endlocal & exit /b %EXITCODE%" in text
    # pause only on the failure path: a successful install must not pause
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("rem"):
            continue
        if "pause" in stripped.lower():
            assert stripped == "if defined RC pause", line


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


# -- start-kindling.cmd ----------------------------------------------------
def _launcher_text() -> str:
    return (ROOT / "start-kindling.cmd").read_text(encoding="utf-8", errors="replace")


def _launcher_block(label: str) -> str:
    """The lines of the launcher between `label` and the next label."""
    lines: list[str] = []
    inside = False
    for line in _launcher_text().splitlines():
        if line.strip().lower() == label:
            inside = True
            continue
        if inside and line.startswith(":"):
            break
        if inside:
            lines.append(line)
    assert lines, f"block {label} not found"
    return "\n".join(lines)


@pytest.mark.parametrize("label", [":installed", ":cancelled"])
def test_launcher_blocks_close_by_themselves(label: str) -> None:
    # Every outcome of a first install closes the window unattended: no
    # pause, exit code 0 so Windows Terminal's closeOnExit removes the tab
    # (a forced kill leaves a dead tab), and at most a bounded countdown so
    # the message stays readable.
    block = _launcher_block(label)
    low = block.lower()
    assert "pause" not in low, label
    assert "exit /b 0" in low, label
    assert "exit /b 1" not in low, label
    assert "timeout /t 10 /nobreak >nul" in block, label


def test_launcher_pythonw_path_closes_the_window() -> None:
    block = _launcher_block(":run")
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    # pythonw branch: start the app, then exit 0 with no pause anywhere before
    # it, so the window closes after handing off to the GUI interpreter
    start = next(i for i, line in enumerate(lines) if line.startswith("start "))
    for line in lines[: start + 1]:
        assert "pause" not in line.lower(), line
    assert any("exit /b 0" in line.lower() for line in lines[start : start + 3])
    # python.exe fallback: the window stays open only when the app itself
    # exited non-zero, and the app's exit code is what the script exits with
    low = block.lower()
    assert 'if not "%rc%"=="0" pause' in low
    assert "endlocal & exit /b %rc%" in low
    # the launcher never forwards its own arguments: a shortcut that carries
    # a stale "app\main.py" would reach the app as a second script argument
    # and argparse would kill a console-less pythonw silently (VM, 2026-12-05)
    assert "%*" not in block


# -- the documented one-liner ----------------------------------------------
_ONE_LINER = (
    'irm https://raw.githubusercontent.com/dennis-kf0rlx/kindling-win/main/install.ps1'
    ' | iex'
)


def test_the_documented_one_liner_is_the_same_in_both_places() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert _ONE_LINER in readme
    # the line has no & in it, so the page needs no HTML escaping
    assert _ONE_LINER in html


def test_the_one_liner_is_the_standard_powershell_shape() -> None:
    # the winutil/uv/Chocolatey line verbatim: irm the script, iex it
    assert _ONE_LINER.startswith("irm ")
    assert _ONE_LINER.endswith("| iex")
    # run in the session the user is already in: no wrapper process. The
    # powershell -Command wrapper that once surrounded this line is what
    # split the pipeline into per-object iex calls on Windows PowerShell
    # 5.1 (VM evidence, 2026-12-05)
    assert "-Command" not in _ONE_LINER
    assert "-join" not in _ONE_LINER
    assert "[char]" not in _ONE_LINER
    # the download-to-temp-file shape stays out: nothing is left on disk
    assert "curl" not in _ONE_LINER.lower()
    assert "%TEMP%" not in _ONE_LINER


# -- install.ps1 ------------------------------------------------------------
def _ps1_text() -> str:
    return (ROOT / "install.ps1").read_text(encoding="utf-8", errors="replace")


def test_the_ps1_installer_keeps_the_boring_promises() -> None:
    # the shipped script itself stays lint-clean: the iex lives only in the
    # documented one-liner (docs are not scanned), never inside the script
    text = _ps1_text().lower()
    for banned in ("runas", "executionpolicy", "iex", "invoke-expression",
                   "stop-process", "taskkill", "terminateprocess"):
        assert banned not in text, banned


def test_the_ps1_installer_reads_robocopy_exit_codes_not_dollar_question() -> None:
    # robocopy exits 1 on a successful copy and $? is False for any nonzero
    # native exit, so gating the copy on $? failed every real update (VM,
    # 2026-12-05); only 8 and up are robocopy errors
    text = _ps1_text()
    assert "$?" not in text
    assert "$LASTEXITCODE -ge 8" in text


def test_the_ps1_installer_mirrors_install_cmd() -> None:
    text = _ps1_text()
    # same target, same archive check, same copy-over-never-replace, same
    # shortcut and hand-off
    assert r"Programs\kindling-win" in text
    assert "tar.exe -tf" in text
    assert "robocopy" in text and "/E" in text
    assert "WScript.Shell" in text and "Kindling.lnk" in text
    assert "Start-Process" in text
    # the one-command line must not open a second terminal: the Python
    # offer happens in the session that is already running. The shortcut
    # may still point at the launcher when Python is missing -- that is
    # the double-click path, where its window is the only window.
    code = "\n".join(line for line in text.splitlines()
                     if not line.strip().startswith("#"))
    launches = [line for line in code.splitlines() if "Start-Process" in line]
    assert launches
    assert all("start-kindling" not in line for line in launches)
    assert "winget" in code
    # failure stays readable: a message, a pause, then exit 1; success
    # unloads the terminal after the hand-off so the focus lands on the
    # window that maps next
    assert "Read-Host" in text
    assert "exit 1" in text
    assert "exit 0" in text
