"""kindling-win: build an OPNsense USB installer from a Windows desktop.

    python app/main.py                 # the window
    python app/main.py --cli doctor     # check this PC
    python app/main.py --cli build --base OPNsense-26.7-vga-amd64.img
    python app/main.py --cli verify --file installer.img

Everything is standard library only. The app never installs anything, never
asks for administrator rights, and never writes to a disk device itself.
"""
from __future__ import annotations

import argparse
import queue
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # allow `python app/main.py` as well as -m app.main
    sys.path.insert(0, str(ROOT))

from kindling_core import __version__, acquire, builder, releases  # noqa: E402
from kindling_core import profile as profile_mod  # noqa: E402
from kindling_core.errors import KindlingError  # noqa: E402

from app import events  # noqa: E402


def _human_bytes(count: int) -> str:
    if count >= 1 << 30:
        return f"{count / (1 << 30):.1f} GB"
    if count >= 1 << 20:
        return f"{count / (1 << 20):.0f} MB"
    if count >= 1 << 10:
        return f"{count / (1 << 10):.0f} kB"
    return f"{count} B"


# --------------------------------------------------------------------------
# the window
# --------------------------------------------------------------------------
def run_gui(state) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from app import dpi
    from app.widgets.logpane import LogPane
    from app.worker import Worker
    from app.pages.build import BuildPage
    from app.pages.done import DonePage
    from app.pages.flash import FlashPage
    from app.pages.image import ImagePage
    from app.pages.settings import SettingsPage
    from app.pages.start import StartPage

    dpi.enable()

    class KindlingApp(tk.Tk):
        PAGES = {"start": StartPage, "image": ImagePage,
                 "settings": SettingsPage, "build": BuildPage,
                 "flash": FlashPage, "done": DonePage}

        def __init__(self, wizard_state) -> None:
            super().__init__()
            self.title("Kindling — OPNsense USB installer")
            self.geometry("940x780")
            self.minsize(860, 680)
            self.state = wizard_state
            self.worker = Worker()
            self.pages: dict = {}
            self.current = None
            self._callbacks = (None, None, None)

            style = ttk.Style(self)
            for theme in ("vista", "winnative", "clam"):
                try:
                    style.theme_use(theme)
                    break
                except tk.TclError:
                    continue
            style.configure("TButton", padding=(10, 5))
            style.configure("TLabel", font=("Segoe UI", 10))
            self.option_add("*Font", ("Segoe UI", 10))

            header = ttk.Frame(self, padding=(24, 16, 24, 4))
            header.pack(fill="x")
            self.title_label = ttk.Label(header, text="", font=("Segoe UI", 16, "bold"))
            self.title_label.pack(anchor="w")
            self.subtitle_label = ttk.Label(header, text="", foreground="#57606a",
                                            wraplength=860, justify="left")
            self.subtitle_label.pack(anchor="w")

            self.container = ttk.Frame(self)
            self.container.pack(fill="both", expand=True)

            bar = ttk.Frame(self, padding=(24, 4))
            bar.pack(fill="x")
            self.progress = ttk.Progressbar(bar, mode="determinate", maximum=1000)
            self.progress.pack(fill="x")
            self.status = ttk.Label(bar, text="Ready.", foreground="#57606a")
            self.status.pack(anchor="w")

            self.log = LogPane(self, rows=8)
            self.log.pack(fill="x", padx=24, pady=(4, 16))

            self.protocol("WM_DELETE_WINDOW", self.on_close)
            self.show("start")
            self.log.append(events.INFO, f"kindling-win {__version__} — "
                                         f"OPNsense {releases.VERSION} support, "
                                         f"nothing to install.")
            self.after(80, self._pump)

        # -- pages --------------------------------------------------------
        def show(self, name: str) -> None:
            page = self.pages.get(name)
            if page is None:
                page = self.PAGES[name](self.container, self)
                self.pages[name] = page
            if self.current is page:
                page.on_show()
                return
            if self.current is not None:
                self.current.on_hide()
                self.current.pack_forget()
            self.current = page
            page.pack(fill="both", expand=True)
            self.title_label.configure(text=page.title)
            self.subtitle_label.configure(text=page.subtitle)
            page.on_show()

        def reset_flow(self) -> None:
            page = self.pages.get("build")
            if page is not None:
                page.finished = False
                page.result = None
                page.built_from = ""
            self.state.output = None
            self.state.save()

        # -- background work ---------------------------------------------
        def run_task(self, job, on_done=None, on_fail=None, on_stop=None) -> bool:
            if self.worker.busy:
                self.log.append(events.WARN, "one job at a time — wait for this to finish")
                return False
            self._callbacks = (on_done, on_fail, on_stop)
            if not self.worker.submit(job):
                return False
            self.status.configure(text="Working…")
            return True

        def _pump(self) -> None:
            try:
                while True:
                    message = self.worker.bus.get_nowait()
                    self._handle(message)
            except queue.Empty:
                pass
            self.after(80, self._pump)

        def _handle(self, message) -> None:
            if isinstance(message, events.Log):
                self.log.append(message.level, message.text)
            elif isinstance(message, events.Progress):
                self._progress(message)
            elif isinstance(message, events.Done):
                callback = self._callbacks[0]
                self._finish()
                if callback is not None:
                    try:
                        callback(message.result)
                    except Exception:  # noqa: BLE001 - never kill the window
                        self.log.append(events.FAIL, traceback.format_exc())
            elif isinstance(message, events.Failed):
                callback = self._callbacks[1]
                self._finish()
                self.log.append(events.FAIL, message.message)
                if callback is not None:
                    callback(message.message)
                else:
                    messagebox.showerror("That did not work", message.message)
            elif isinstance(message, events.Stopped):
                callback = self._callbacks[2]
                self._finish()
                self.log.append(events.WARN, message.message)
                if callback is not None:
                    callback()

        def _progress(self, message) -> None:
            if message.total > 0:
                self.progress.configure(mode="determinate",
                                        value=message.fraction * 1000)
                self.status.configure(
                    text=f"{message.note}: {_human_bytes(message.done)} of "
                         f"{_human_bytes(message.total)} "
                         f"({message.fraction * 100:.0f}%)")
            else:
                self.status.configure(text=message.note or "Working…")

        def _finish(self) -> None:
            self._callbacks = (None, None, None)
            self.progress.configure(value=0)
            self.status.configure(text="Ready.")

        # -- shared actions ----------------------------------------------
        def pick_output(self) -> bool:
            initial = self.state.output or self.state.image
            folder = initial.parent if initial else acquire.download_dir()
            chosen = filedialog.asksaveasfilename(
                title="Where should installer.img go?",
                initialdir=str(folder), initialfile="installer.img",
                defaultextension=".img",
                filetypes=[("Disk image", "*.img")])
            if not chosen:
                return False
            self.state.output = Path(chosen)
            self.state.save()
            return True

        def check_file(self) -> None:
            chosen = filedialog.askopenfilename(
                title="Choose the installer image to check",
                initialdir=str(acquire.download_dir()),
                filetypes=[("Disk image", "*.img"), ("All files", "*.*")])
            if not chosen:
                return
            path = Path(chosen)
            sidecar = path.with_suffix(".deploy.json")
            deploy = sidecar if sidecar.is_file() else acquire.cache_root() / "deploy.json"
            if not sidecar.is_file():
                profile_mod.dump(self.state.profile, deploy)

            def job(ctx):
                return builder.build(path, path, deploy, verify_only=True,
                                     notes=ctx.note, cancel=ctx.cancelled)

            def done(result):
                messagebox.showinfo(
                    "This file is complete",
                    f"{path.name}\n\nIt is a complete kindling installer: the "
                    f"loader, the payload and the original /etc/rc are all in "
                    f"place.")
                self.log.append(events.OK, f"{path.name} checks out")
                self.state.output = path
                self.state.save()

            self.run_task(job, on_done=done)

        # -- closing ------------------------------------------------------
        def on_close(self) -> None:
            if self.worker.busy:
                stop = messagebox.askyesno(
                    "Still working",
                    "A job is running. Stop it and close?")
                if not stop:
                    return
                self.worker.cancel()
                self.worker.wait(3.0)
            self.destroy()

    app = KindlingApp(state)
    app.mainloop()
    return 0


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------
def _note(level: str, text: str) -> None:
    print(f"[{level}] {text}")


def _progress(done: int, total: int, note: str) -> None:
    """One rewriting line on a terminal; occasional lines when piped to a file."""
    if not total:
        return
    percent = done * 100 // total
    if sys.stdout.isatty():
        print(f"\r{note} {percent:3d}%  ", end="", flush=True)
    elif percent % 10 == 0:
        print(f"[{percent:3d}%] {note}", flush=True)


def doctor() -> int:
    ok = True
    print(f"kindling-win {__version__} (OPNsense {releases.VERSION})")
    print(f"python      : {sys.version.split()[0]} ({sys.platform})")
    if sys.version_info < (3, 9):
        print("              too old; Python 3.9 or newer is needed")
        ok = False
    try:
        import tkinter  # noqa: F401

        print("tkinter     : present (the window can open)")
    except ImportError:
        print("tkinter     : MISSING (reinstall Python and keep 'tcl/tk and IDLE' ticked)")
        ok = False
    cache = acquire.cache_root()
    print(f"cache       : {cache}")
    try:
        cache.mkdir(parents=True, exist_ok=True)
        probe = cache / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        import shutil

        free = shutil.disk_usage(cache).free
        print(f"free space  : {_human_bytes(free)} (a build needs about 3 GB)")
    except OSError as exc:
        print(f"              cannot write there: {exc}")
        ok = False
    image = acquire.download_dir() / releases.img_name()
    print(f"image       : {image} ({'present' if image.is_file() else 'not downloaded yet'})")
    writers = []
    for name, finder in (("Rufus", "find_rufus"), ("balenaEtcher", "find_etcher")):
        from app import flash_assist

        found = getattr(flash_assist, finder)()
        writers.append(f"{name}: {found}" if found else f"{name}: not found")
    print("writers     : " + "; ".join(writers))
    print("result      : " + ("ready" if ok else "problems above"))
    return 0 if ok else 1


def cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kindling-win --cli")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="check this PC")

    download = sub.add_parser("download", help="fetch and unpack the OPNsense image")
    download.add_argument("--dir", type=Path, default=None)

    build = sub.add_parser("build", help="build installer.img")
    build.add_argument("--base", type=Path, required=True)
    build.add_argument("--output", type=Path, default=Path("installer.img"))
    build.add_argument("--deploy", type=Path,
                       default=ROOT / "kindling_core" / "assets" / "deploy.json")
    build.add_argument("--force", action="store_true",
                       help="replace the output if it already exists")

    verify = sub.add_parser("verify", help="check a finished installer image")
    verify.add_argument("--file", type=Path, required=True)
    verify.add_argument("--deploy", type=Path,
                        default=ROOT / "kindling_core" / "assets" / "deploy.json")

    args = parser.parse_args(argv)
    try:
        if args.command == "doctor":
            return doctor()
        if args.command == "download":
            image = acquire.ensure_image(args.dir, progress=_progress, notes=_note)
            print(f"\n{image}")
            return 0
        if args.command == "build":
            result = builder.build(args.base, args.output, args.deploy,
                                   overwrite=args.force, progress=_progress,
                                   notes=_note)
            print(f"\n{result.output}\nsha256 {result.sha256}")
            return 0
        if args.command == "verify":
            builder.build(args.file, args.file, args.deploy, verify_only=True,
                          notes=_note)
            print("OK: this is a complete kindling installer")
            return 0
    except KindlingError as exc:
        print(f"\nkindling: {exc}", file=sys.stderr)
        return 1
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--cli":
        return cli(argv[1:])
    parser = argparse.ArgumentParser(description="kindling-win")
    parser.add_argument("--cli", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--version", action="version", version=__version__)
    parser.parse_args(argv)
    from app.state import WizardState

    return run_gui(WizardState.load())


if __name__ == "__main__":
    sys.exit(main())
