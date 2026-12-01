# Versions

## OPNsense

| OPNsense | image | builder | notes |
|---|---|---|---|
| 26.7 | `OPNsense-26.7-vga-amd64.img` | supported | the version kindling-win downloads by default |

Only the **vga** (amd64) image is supported. The nano, serial and dvd images
have a different layout and are rejected before the download starts.

Changing the supported version is a one-line edit in `kindling_core/releases.py`
plus a row here and an acceptance run (below).

## kindling-win

| version | state |
|---|---|
| 0.1.0 | the wizard, the downloader, the builder and the Rufus hand-off |

## What has been checked

- **Unit tests** (`python -m pytest -q`) pass on Linux with Python 3.10, 3.13 and 3.14,
  and on Windows (CI, Python 3.12). They cover the profile validator, the
  download/resume/checksum paths, the `bz2` unpacker, the builder's guards, the
  worker thread, the flash hand-off and both repository guards.
- **The builder is the same code that produced the reference image.** kindling
  3da318d built `installer.img` from the official 26.7 vga download and got

      sha256 65fa63cb7285e83bc7e394d796b5c4e3b3d689d44d6c158688e3ced6a01297a8

  identically on Linux and from a Windows 11 VM (the latter via
  `tools/windows-bootstrap.ps1`). kindling-win carries that builder; the patch
  offsets, payload bytes and manifest format are unchanged. Re-check on any
  machine with a stock image present:

      python tools/check_golden.py --base OPNsense-26.7-vga-amd64.img

- **Repository guards** run in CI on every push: no compiled binaries, and no
  raw disk / elevation / download-and-execute patterns in the shipped code.

## What has not been checked yet

- The **window itself on Windows** (clicking through the wizard, the file
  dialogs, the progress display) has not been through a hands-on run. The
  Windows CI job imports every module and runs the command line, and the GUI is
  plain Tkinter, but that is not the same as clicking it.
- The **Rufus hand-off** on a real machine: the app only starts Rufus with the
  image selected; the write itself is Rufus's.
- A stick written from an image built by this app booting a physical mini-PC.

These are the four acceptance checks to do before calling a release final:

1. Build from the 26.7 vga image on Windows; hash equals the reference above.
2. No UAC prompt anywhere; nothing in Task Manager but `python.exe`.
3. Defender full scan of the folder and the built image: no detections.
4. Rufus writes the image to a stick; the stick boots and the install halts by
   itself in about a minute.

## Python

3.10 or newer, standard library only, no third-party packages at run time.
Tkinter is required for the window (it ships with the python.org installer).
