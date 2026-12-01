# Versions

## OPNsense

| OPNsense | image | builder | notes |
|---|---|---|---|
| 26.7 | `OPNsense-26.7-vga-amd64.img` | supported | the version kindling-win downloads by default |

The version is read from each image before it is used
(`/usr/local/opnsense/version/core`), so a hand-picked file is labelled with
what it actually is, and anything that is not an OPNsense disk image is refused
on the spot. Only the **vga** (amd64) image is supported. The nano, serial and dvd images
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
- **The builder is byte-identical to kindling's.** Built the same stock image
  with kindling 3da318d's `build/make_installer.py` and with
  `kindling_core/builder.py`; both produced

      sha256 90af562f74d1a1680fc62d8f6d561aac0693148848da756b1c244cec234cabab

  so the port changed no bytes (the refactor touched reporting and guards
  only). The reference image for the project as a whole is

      65fa63cb7285e83bc7e394d796b5c4e3b3d689d44d6c158688e3ced6a01297a8

  produced by kindling from the pristine official download, and reproduced from
  a Windows 11 VM. It is the image for the profile shipped in
  `kindling_core/assets/deploy.json` (LAN `192.168.77.1`), which is also what
  `--cli build` uses by default. The window starts from `192.168.1.1`
  (OPNsense's own default LAN), so a GUI build with untouched settings is a
  different - equally valid - image. Checking it needs exactly that download (2,642,520,064
  bytes); `--cli download` fetches it:

      python app/main.py --cli download
      python tools/check_golden.py --base <cache>/images/OPNsense-26.7-vga-amd64.img

  A copy that has been written to a stick and read back, or that already had an
  EFI payload on it, gives a different (still correct) image and will not match.

- **Repository guards** run in CI on every push: no compiled binaries, and no
  raw disk / elevation / download-and-execute patterns in the shipped code.

- **The whole path was run end to end on a clean machine**: `--cli download`
  fetched `OPNsense-26.7-vga-amd64.img.bz2` from `pkg.opnsense.org` (471 MB),
  checked it against OPNsense's published SHA-256, unpacked it with `bz2`, and
  `tools/check_golden.py` built `installer.img` from that exact file and got

      65fa63cb7285e83bc7e394d796b5c4e3b3d689d44d6c158688e3ced6a01297a8

  which is the reference hash. The same builder ran through the Windows job in
  CI, and produced this same image from a Windows 11 VM with kindling 3da318d.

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
