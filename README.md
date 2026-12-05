# kindling-win

Build a USB stick that installs OPNsense and sets it up by itself — from a
Windows desktop, with a window, without a command line and without installing
anything.

This is the Windows front end for [kindling](https://github.com/dennis-kf0rlx/kindling).
It uses the same builder, so the image it produces is byte-for-byte the image the
Linux and macOS flow produces. Nothing here is compiled: it is Python source you
can read, run, and check.

## What it does

1. Lets you pick the official OPNsense download, or fetches it for you and
   checks it against OPNsense's published SHA-256.
2. Asks for the handful of settings the firewall needs — in practice, just the
   LAN address.
3. Builds the installer image — `OPN-image-<stamp>.img` by default — and shows
   you every step while it works.
4. Walks you through writing that file to a USB stick with Rufus.

## What it deliberately does not do

- **It does not write to the USB stick itself.** Opening a raw disk from a
  script is exactly the behaviour antivirus software exists to stop, and one
  wrong click erases the wrong disk. Rufus is signed, well known, and does this
  one job properly — the app starts it with the image already selected.
- **It does not ask for administrator rights.** There is no UAC prompt.
- **It does not install anything.** No Python packages, no 7-Zip, no drivers.
  The only exception is the one you are asked about: if Python is missing, the
  launcher offers to install Python itself with winget, and does nothing unless
  you answer `y`.
- **It does not download programs.** Only the OPNsense image, over HTTPS.
- **It does not change or redistribute OPNsense.** It copies your download and
  patches the copy.

The details are in [docs/DEFENDER.md](docs/DEFENDER.md), which also explains what
to do if Windows shows a warning anyway.

## What you need

- Windows 10 or 11
- Python 3.10 or newer. If it is missing, `start-kindling.cmd` asks whether to
  install the latest one with winget — answer `y` and it does that, and nothing
  else. (`python.org` works too: tick **Add python.exe to PATH**.)
- The OPNsense **vga** image (the app can download it) — about 470 MB
- A USB stick of 4 GB or more. Everything on it will be erased.
- [Rufus](https://rufus.ie/) (a single small `.exe`, no installer)

## Step 1: get the files

Pick either way; both end with the same source on your disk.

**One command.** In a PowerShell window, the winutil way:

```powershell
irm https://raw.githubusercontent.com/dennis-kf0rlx/kindling-win/main/install.ps1 | iex
```

That is the standard install line winutil, uv and Chocolatey document: `irm`
the script, `iex` it, in the session you are already in. No wrapper process —
the `powershell -Command` wrapper that once surrounded this line is what split
the pipeline into per-object `iex` calls on Windows PowerShell 5.1 — and
execution policy never gates an in-process `irm | iex` (it gates `.ps1`
files), so there is nothing to bypass. Command Prompt has no `irm`; from cmd,
use the ZIP below. The script itself never lands on disk. The URL is raw
GitHubusercontent, so it serves whatever is on `main` the moment it is pushed.

Running it again updates the copy in place — the app may be open; it picks the
new version up next time it starts.

It fetches this repository's archive over HTTPS, unpacks it into
`%LOCALAPPDATA%\Programs\kindling-win`, puts a **Kindling** shortcut with its
own flame icon in your Downloads folder, and starts Kindling in a window of
its own, unloading the terminal afterwards so Kindling arrives in the
foreground — no administrator rights, nothing installed system-wide; if
Python is missing the line asks right there, in the same window, and
installs it with winget when you say y; a failed install says why and waits
for a key.
`install.ps1` is the whole installer and you can read it before running it;
the only thing it starts is the program it just installed.

**Or the ZIP.** On GitHub, click **Code → Download ZIP**, then right-click the
download and choose **Extract All**. Put the folder anywhere you like — your
Documents folder, the Desktop, a OneDrive folder. Nothing is installed
system-wide either way; only that one folder appears.

## Step 2: start it

After the one-command install Kindling is already open; this step is for the
ZIP install, or to start it again later.

Open that folder and double-click **`start-kindling.cmd`** (with the one-command
install it is `%LOCALAPPDATA%\Programs\kindling-win`). (In a
PowerShell window the name alone will not run — type `.\start-kindling.cmd`, or
just run `python app\main.py`.)

A window opens in the foreground, and nothing else: the launcher hands off to
`pythonw.exe`, so no console window is left behind. Only one Kindling window can run at a time —
starting it again brings the open one to the front instead of opening a second. If the app ever fails to start, run
`start-kindling.cmd` from a Command Prompt and the console shows the reason;
when the app itself is what failed, it stays open until you press a key.

If Python is missing, the launcher asks *"Install the latest Python now?
[y/N]"*. `y` installs it with winget and carries on; `n` changes nothing and
tells you where to get it.

## Step 3: build the image

- **Build a USB stick** — the main path.
- On the image screen, either **Download OPNsense 26.7** (the app fetches,
  checks and unpacks it for you, so 7-Zip is not needed) or **Choose a file**
  if you already have the `.img` or the `.bz2`. Either way the app reads the
  version out of the image and says so: a different OPNsense release is allowed
  but flagged as untested, and a file that is not an OPNsense image at all is
  refused there rather than failing later.
- On the settings screen, check the **firewall address**. It starts at
  `192.168.1.1`, which is both OPNsense's own default and what most home
  routers use, so if you are replacing one it is probably already right. The
  handed-out range fills in by itself. Everything else has a sensible default;
  the advanced panel is there if you need it.
  If your *current* router also sits on `192.168.1.1`, either unplug it while
  you set this one up or give the firewall a different address here.
- Click **Next: build**. It takes a few seconds. The window shows the steps and
  finishes with the SHA-256 of the file it made.

Downloads go where Windows downloads always go: the **Downloads** folder. The
`.bz2` stays there, the unpacked `.img` lands next to it, and the build writes `OPN-image-<stamp>.img`
beside them. The original download is never modified, and
nothing is remembered between runs: each launch starts with no image chosen and
the default settings.

## Step 4: write the stick

- Plug the stick in. **Everything on it will be erased.**
- Click **Open Rufus with this image**. If Rufus is not installed, get it from
  <https://rufus.ie/> and choose the image shown on screen.
- In Rufus, pick the stick under **Device**, check the size, click **START**,
  then **OK**. Rufus warns the image is not an ISO and offers **DD Image**
  mode — accept that.

## Step 5: install

1. Switch the firewall PC off, plug the stick in, switch it on.
2. Press the boot-menu key immediately — usually **F12**, **F11**, **F10** or
   **Esc** — and choose the USB stick.
3. The installer prints progress and switches the PC off after about a minute.
4. Unplug the stick, switch the PC on normally. OPNsense starts with your
   settings.
5. On a computer plugged into the LAN side, open `https://` and the address you
   chose.

The login is whatever the stock image had: on an official OPNsense download that
is `root` / `opnsense`.

## Settings reference

The window writes the same `deploy.json` the Linux flow uses.

| setting | what it means |
|---|---|
| Firewall address (`lan.ip`) | The firewall's own address on your network. The only required setting. |
| Subnet size (`lan.subnet`) | `24` is the usual home choice. |
| Handed-out range (`lan.dhcp_start`, `lan.dhcp_end`) | Addresses the firewall gives to your devices. Suggested automatically. |
| Internet connection (`wan`) | `dhcp` means "ask the provider". `static` needs an address and gateway. |
| Host name, domain (`system`) | The box's name on your network. |
| Advanced: install onto disk | `auto` is right unless the PC has more than one disk. |
| Advanced: WAN/LAN port | Only if the automatic port choice is wrong, e.g. `igc0` / `igc1`. |
| Advanced: SSH public key | Lets you log in over SSH on the LAN. |
| Advanced: root password hash | A bcrypt hash (`$2y$10$…`), so the box is not left on the stock login. |
| Advanced: when finished | Switch off (default) or restart. |

Every value is checked with the same code that runs on the firewall, so a typo
is caught before anything is written to a stick.

## Command line

The window is a front end; the work can also be done from a terminal:

```bat
python app\main.py --cli doctor
python app\main.py --cli download
python app\main.py --cli build --base OPNsense-26.7-vga-amd64.img --output installer.img
python app\main.py --cli verify --file installer.img
```

`doctor` reports the Python version, tkinter, free space and whether Rufus was
found. `--cli` paths are useful on any OS; the GUI is Windows-first but runs
wherever Tkinter does.

## Before you plug it in

The installed box is a stock OPNsense with your addresses filled in. It is not
hardened: change the root password, make your own admin user, read the firewall
rules, update OPNsense, and check the WAN side is closed from outside. See
[Before you plug it in](https://github.com/dennis-kf0rlx/kindling#before-you-plug-it-in)
in the main project.

## If something goes wrong

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md). The log pane has **Copy** and
**Save** buttons — paste that into a bug report and the problem is usually
obvious.

## Credits and licence

The builder, the installer payload and the settings format come from
[kindling](https://github.com/dennis-kf0rlx/kindling), MIT, same author.
Copies are kept byte-identical and audited by `tools/sync_core.py`; see
`kindling_core/provenance.json`.

OPNsense is a registered trademark of Deciso B.V.; FreeBSD of The FreeBSD
Foundation. This project is not affiliated with, endorsed by, or supported by
either. It does not ship or redistribute OPNsense code — it downloads OPNsense's
own image at your request.

MIT, see [LICENSE](LICENSE).

AI note: written with an AI assistant, reviewed and tested by the author. The
build is checked against the reference image hash in `VERSIONS.md`.
