# Troubleshooting

The log pane at the bottom of the window is the first place to look. **Copy**
puts it on the clipboard; **Save** writes it to a file. **Details** shows the
technical lines (file sizes, `/etc/rc`, EFI offsets, which TLS fallback ran) —
include those when reporting a bug, they are not shown by default.

## Getting the files

**The install URL does not download anything.**
`dennis-kf0rlx.github.io` is a separate host from `github.com`, and some
networks — school, work, a filtered router — block it while leaving GitHub
alone. Use the fallback in the README (the same file on
`raw.githubusercontent.com`), or the ZIP download.

**`curl.exe` says it is not a command.**
It ships with Windows 10 (1803 and newer) and Windows 11. If it is missing, use
**Code → Download ZIP** on the project page and extract that instead — the
result is the same folder.

**The install says the download "did not arrive".**
Something on the network blocked `github.com` or rewrote the page — a proxy, a
captive portal, an antivirus web filter. The installer checks that the download
is really an archive and stops before touching your disk if it is not. Use the
ZIP download from a network where `github.com` loads.

**The install says the files could not be moved.**
It copies over an existing install rather than deleting the folder, so the usual
cause is a file left open in an editor or a second installer running. Close those
and run it again; the app itself may stay open — the copy is updated and the new
version starts next time.

**There is no Kindling shortcut in your Downloads folder.**
The install says so in its last few lines when Windows refuses to make one
(a locked-down Downloads folder, for instance). Nothing is lost: `start-kindling.cmd`
in the install folder does the same thing. To make the shortcut by hand,
right-click `start-kindling.cmd` → *Send to* → *Desktop (create shortcut)*.

**In PowerShell, `curl -fsSL` complains about parameters.**
`curl` in Windows PowerShell is an alias for `Invoke-WebRequest`, which takes
different ones. Type `curl.exe` (with the extension) or use a Command Prompt.

## Python

**The settings screen shows an address I did not type.**
It should not: nothing is remembered between runs, every start begins at
`192.168.1.1` with no image chosen. The window deletes
`%LOCALAPPDATA%\kindling\state.json` at start-up if an older version left one;
if this happens anyway, tell me.

**The launcher asks "Install the latest Python now? [y/N]"**
Answer `y`: it runs `winget install` for the latest Python and then starts
kindling. Answer `n` (or Enter): nothing is installed or changed, and it tells
you where to get Python. If you install Python by hand, tick **Add python.exe to
PATH** on the first screen and reopen `start-kindling.cmd`.

**"Python was not found; run without arguments to install from the Microsoft
Store…"**
That is the Microsoft Store *alias stub*, not Python. The launcher skips it and
looks for a real interpreter; if it still ends up there, take the Store alias
off under Settings → Apps → Advanced app settings → App execution aliases, or
install Python from python.org.

**The window does not open, and the console shows an error about `tkinter`.**
Reinstall Python (or choose *Modify*) and make sure **tcl/tk and IDLE** is
ticked. On Linux, install `python3-tk`.

**`python app\main.py --cli doctor`** tells you what this PC has: Python
version, tkinter, free space, cached images and whether Rufus was found.

**"start-kindling.cmd is not recognized as the name of a cmdlet…"**
PowerShell will not run a program from the current folder by name. Type
`.\start-kindling.cmd` instead, or double-click the file in Explorer, or run
`python app\main.py`. (cmd.exe does not have this rule.)

## The download

**"certificate verify failed: unable to get local issuer certificate"**
TLS fell over while fetching the checksum list or the image. The app handles
this in layers: it retries with every certificate in the Windows store loaded
explicitly, then downloads with Windows' own `curl.exe`, which builds the chain
the way a browser does (including fetching a missing intermediate certificate).
If all three fail, the PC itself cannot verify `opnsense.org`: check the date
and time are right (a wrong clock breaks TLS), run Windows Update, or download
the image on another machine and use **Choose a file**.

**"could not download the image"**
The app tries OPNsense's package server first, then three mirrors. Check that
the PC is online and not behind a proxy that blocks large HTTPS downloads. As a
fallback, download the image yourself from <https://opnsense.org/download/>
(choose **vga**, **amd64**), then use **Choose a file**.

**"the downloaded file does not match the published checksum"**
Something changed the bytes in transit (a captive portal, a broken proxy, a
half-finished download). Delete the `.bz2` in the cache folder the app shows in
the log — your Downloads folder — and try again.

**"is the nano/serial/dvd build"**
Only the **vga** image works; it is the full disk image for a normal PC. Others
have a different layout.

## The build

**"This does not look like an OPNsense disk image"**
The app reads `/usr/local/opnsense/version/core` out of the file; if that is not
there, the file is not an OPNsense `vga` disk image (a `.bz2`, an ISO, a random
`.img`, a prepared installer). Unpack the download or pick the right file.

**"OPNsense X — kindling is tested on 26.7"**
You chose a different release. It is allowed, but the result is not the tested
build; if it fails, it fails in ways this project has not seen. The reference is
in [VERSIONS.md](VERSIONS.md).

**"not an OPNsense disk image kindling understands"**
The file you picked is not the unpacked `.img`. The download arrives as
`…img.bz2`; the app unpacks it for you, but if you are choosing a file by hand,
pick the `.img`.

**"is already a kindling installer"**
You pointed the app at a previously built `installer.img`. It cannot be built
again — the original `/etc/rc` would be lost. Choose the stock OPNsense image
instead.

**"needs N bytes but the file on the image is only M bytes"**, or
**"spans N bytes, more than one UFS2 block"**
This OPNsense version changed the size of the files kindling replaces. Nothing
can be done in the app; it is a builder limitation. Use the version listed in
[VERSIONS.md](VERSIONS.md), and open an issue with the image version.

**"not enough room"**
A build needs room for the stock image plus a full copy, about 5 GB in total.
Free some space, or pick an output folder on another disk with **Back** →
change the destination.

**The build stops at the copy step, or the file is half-written.**
Stopping cancels safely and deletes the partial file. If the app was killed,
delete `installer.img` and any `installer.img.part` and build again.

**"the output would overwrite the original image"**
Choose a different output name; the stock image is never written to.

## The stick

**Windows asks whether Rufus may make changes, and I said no.**
Rufus needs administrator rights to write a stick, so Windows raises its usual
prompt when the app starts it. Click **Open Rufus with this image** again and
answer **Yes**; declining only means Rufus never starts.

**Rufus is not found.**
Download it from <https://rufus.ie/> (a single `.exe`, no installer). Run it,
click **SELECT**, choose the `installer.img` the app built, pick the stick,
**START**.

**Rufus says the image is not an ISO.**
That is expected. Accept **DD Image** mode.

**The PC does not boot from the stick.**
- Press the boot-menu key (F12/F11/F10/Esc) *during* the first second of power-on.
- Try another USB port, ideally one on the back of the machine.
- Make sure Secure Boot is not blocking the stick; OPNsense images are signed for
  UEFI boot, but some firmware needs CSM or an explicit "USB" boot entry.
- Check the stick size: 4 GB or more, and written as an image, not copied as a
  file.

**The install starts over again after the reboot.**
In a virtual machine, take the installer disk out of the VM before booting the
installed system. On real hardware, unplug the stick when the PC switches off.

## Windows and antivirus

**Windows shows a warning, or Defender quarantines something.**
See [docs/DEFENDER.md](docs/DEFENDER.md) for exactly what this program does and
does not do, and how to check a warning instead of clicking past it. The short
version: the app downloads one file from opnsense.org, writes files in your own
folders, and starts Rufus. It never asks for administrator rights, never opens a
disk device, and never runs anything it downloaded.
