# Why this app looks boring to antivirus software

kindling-win does very little, on purpose. There is no `.exe` to sign, no
installer, no packed archive, no obfuscation, and no behaviour that looks like
something trying to hide. This page is the checklist to hold the app to.

## What the program actually does

| It does | Where |
|---|---|
| HTTPS GET from `pkg.opnsense.org` (or an official mirror) for the OPNsense image and its checksum file | `kindling_core/acquire.py` |
| Hashes and unpacks that `.bz2` in your Downloads folder | `kindling_core/acquire.py` |
| Reads and writes ordinary files you choose: the stock image, `installer.img`, `deploy.json` | `kindling_core/builder.py` |
| Starts Rufus, if installed, with the image path as an argument | `app/flash_assist.py` |
| Draws a window with Tkinter | `app/` |
| Puts one shortcut (with `kindling.ico`) in your Downloads folder, starts the app, and exits 0 so the terminal closes itself (it pauses on failure, so the reason stays readable), when you use the one-command install | `install.cmd`, `install.ps1` |

## What it never does

- **No administrator rights, no UAC.** There is no elevation code at all.
- **No raw disk access.** No `\\.\PhysicalDrive`, no device handles, no volume
  locking, no wiping. That is Rufus's job, with Rufus's signature on it.
- **No self-update, no scheduled task, no registry keys, no startup entries.**
- **No `pip install`, no downloads of programs, no `curl | shell`.** The one
  program that can be installed is Python itself, by the launcher, with
  Microsoft's winget, and only after you answer `y` to a question on the
  console.
- **No shell strings.** Programs are started from a list of fixed arguments.
- **No packed or downloaded code**, no `exec`/`eval` of remote content.
- **No network listener.** Nothing can connect to it.
- **`ctypes` in exactly one file**, `app/dpi.py`, and only to tell Windows the
  window can scale itself.

The one-command install is the one deliberate download-and-run in this
project, and it is separate from the app: the documented line fetches
`install.ps1` from raw GitHubusercontent and runs it in memory — the
`irm | iex` line winutil, uv and Chocolatey use, run in the session the user
is already in (the `powershell -Command` wrapper that once surrounded this
line is what split the pipeline into per-object `iex` calls on Windows
PowerShell 5.1) — so no script is written to disk and SmartScreen has no new
downloaded file to flag. The script fetches this
repository's archive, checks that it is an archive, and unpacks it with
Windows' own `tar.exe` into `%LOCALAPPDATA%\Programs`. It runs none of the
downloaded code, needs no administrator rights, and is a file you can read
before running it. The ZIP download runs the same install from `install.cmd`,
with no in-memory step at all — the result is identical.

Two scripts in `tools/` enforce this in CI:
`tools/no_binaries.py` (no compiled or packed files in the repository) and
`tools/defender_lint.py` (no raw disk, elevation, download-and-execute or
run-time package installs in the shipped code).

## If Windows warns anyway

1. **Check the file's origin.** Right-click the ZIP → *Properties*. If it says
   *This file came from another computer*, click **Unblock** before extracting.
   Extracted files can carry the mark too; **Unblock** fixes that.
2. **Read the warning.** Defender names the file and the reason. A warning about
   `start-kindling.cmd` usually means SmartScreen has simply never seen this
   file before (it is unsigned, like every source-downloaded script).
3. **Check what it is.** `start-kindling.cmd` is a few readable lines that call
   `py -3 app\main.py` and, if Python is missing, print a link. Open it in
   Notepad. `app/` is plain Python.
4. **Submit it.** Defender and SmartScreen have *Report a file as safe* / submit
   links; a false positive on a small open-source tool is common and gets fixed.
5. **Run it from a terminal instead.** `python app\main.py` in the unzipped
   folder avoids the launcher entirely.

The most useful thing to attach to a bug report is the log pane contents
(**Copy** / **Save** in the window) and the exact Defender detection name and
path.
