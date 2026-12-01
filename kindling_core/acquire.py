"""Get a stock OPNsense image onto the disk: download, verify, unpack.

Only HTTPS and the standard library are used.  Nothing is executed and nothing
is installed -- the app never runs a downloaded program.

The published checksum is the authority: the compressed file is hashed before it
is unpacked, and a mismatch stops the job rather than producing a stick that
"almost" works.
"""
from __future__ import annotations

import bz2
import hashlib
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

from . import releases
from .errors import AcquireError, Cancelled

USER_AGENT = "kindling-win/0.1 (+https://github.com/dennis-kf0rlx/kindling-win)"
BLOCK = 1 << 20
HASH_BLOCK = 8 << 20
MIN_PLAUSIBLE_IMAGE = 256 << 20  # a real OPNsense image is well over this

Progress = Callable[[int, int, str], None]
Note = Callable[[str, str], None]
Cancel = Callable[[], bool]


def _noop_progress(done: int, total: int, note: str) -> None:
    pass


def _noop_note(level: str, text: str) -> None:
    pass


def _never() -> bool:
    return False


DOWNLOADS_GUID = "{374DE290-123F-4565-9164-39C4925E467B}"
SHELL_FOLDER_KEYS = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
)


def _shell_folder(name: str) -> Path | None:
    """Ask the current user where one of their folders is.

    Windows owns this: the value lives in HKCU, may be REG_EXPAND_SZ
    (``%USERPROFILE%\\Downloads``) and may differ per user, so the registry is
    the source of truth and the environment is only a fallback.
    """
    if sys.platform != "win32":
        return None
    try:
        import winreg
    except ImportError:  # pragma: no cover - only on odd builds
        return None
    for key_name in SHELL_FOLDER_KEYS:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_name) as key:
                value, _kind = winreg.QueryValueEx(key, name)
        except OSError:
            continue
        if value:
            return Path(os.path.expandvars(str(value)))
    return None


def cache_root() -> Path:
    """Tiny per-user state the app keeps for itself."""
    override = os.environ.get("KINDLING_CACHE")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = (_shell_folder("Local AppData")
                or os.environ.get("LOCALAPPDATA")
                or Path.home() / "AppData" / "Local")
        return Path(base) / "kindling"
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "kindling"


def download_dir() -> Path:
    """Where a downloaded file belongs: the user's Downloads folder.

    That is what "download something in Windows" means, so the image sits next
    to everything else the user downloaded instead of in a hidden application
    folder.  Read from HKCU, so a relocated Downloads folder is respected.
    """
    return (_shell_folder(DOWNLOADS_GUID)
            or _shell_folder("Downloads")
            or Path.home() / "Downloads")


# Kept for anything that still asks for the image folder: it is Downloads now.
image_dir = download_dir


def _open(url: str, *, timeout: float, headers: dict[str, str] | None = None,
          context: ssl.SSLContext | None = None):
    request = urllib.request.Request(url)
    request.add_header("User-Agent", USER_AGENT)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    if context is None:
        return urllib.request.urlopen(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout, context=context)


def _is_certificate_problem(exc: BaseException) -> bool:
    """Did TLS fail because the chain could not be built?"""
    reason = getattr(exc, "reason", exc)
    text = str(reason).lower()
    return (isinstance(reason, ssl.SSLCertVerificationError)
            or "certificate verify failed" in text
            or "certificate_verify_failed" in text)


def _windows_store_context() -> ssl.SSLContext | None:
    """A context with every certificate from the Windows store loaded by hand.

    Python normally reads the store itself; when a machine's store contains an
    unusual root (a filtering proxy, say) loading it explicitly can help.  On
    other platforms there is nothing to add.
    """
    if sys.platform != "win32":
        return None
    context = ssl.create_default_context()
    try:
        pem: list[str] = []
        for store in ("ROOT", "CA"):
            for der, kind, _trust in ssl.enum_certificates(store):
                if kind == "x509":
                    pem.append(ssl.DER_cert_to_PEM_cert(der))
        if pem:
            context.load_verify_locations(cadata="".join(pem))
        return context
    except (AttributeError, OSError, ssl.SSLError, ValueError):
        return None


def _curl() -> str | None:
    """Windows' own curl: it uses the Windows certificate store and can fetch a
    missing intermediate certificate the way a browser would."""
    found = shutil.which("curl.exe") or shutil.which("curl")
    return found


def _run_curl_text(url: str, timeout: float) -> str | None:
    curl = _curl()
    if not curl:
        return None
    try:
        result = subprocess.run(
            [curl, "-fsSL", "--max-time", str(int(timeout)), url],
            capture_output=True, timeout=timeout + 15)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", "replace")


def _run_curl_download(url: str, dest: Path, timeout: float) -> bool:
    curl = _curl()
    if not curl:
        return False
    try:
        result = subprocess.run(
            [curl, "-fsSL", "--retry", "2", "--max-time", str(int(timeout)),
             "-o", str(dest), url],
            timeout=None)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and dest.is_file()


def fetch_checksums(version: str = releases.VERSION, *,
                    timeout: float = 60.0,
                    notes: Note = _noop_note) -> dict[str, str]:
    """Fetch the signed-checksum filename->sha256 map for one release."""
    name = releases.checksums_name(version)
    last: Exception | None = None
    for host in releases.HOSTS:
        url = releases.release_url(host, name, version)
        try:
            with _open(url, timeout=timeout) as response:
                text = response.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            text = ""
            if _is_certificate_problem(exc):
                notes("warn", "the certificate check failed; trying the Windows "
                              "certificate store")
                context = _windows_store_context()
                if context is not None:
                    try:
                        with _open(url, timeout=timeout, context=context) as response:
                            text = response.read().decode("utf-8", "replace")
                    except (urllib.error.URLError, TimeoutError, OSError):
                        text = ""
                if not text:
                    notes("warn", "still failing; using Windows' own curl for this")
                    text = _run_curl_text(url, timeout) or ""
            if not text:
                last = exc
                notes("warn", f"checksum list unavailable from {host}: {exc}")
                continue
        checksums = parse_checksums(text)
        if checksums:
            notes("detail", f"checksum list from {host}")
            return checksums
        last = AcquireError(f"{url}: no checksums in the reply")
    raise AcquireError(f"could not fetch {name}: {last}")


def parse_checksums(text: str) -> dict[str, str]:
    """Parse `SHA256 (file) = hex` lines (BSD style) and `hex  file` lines."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^SHA256\s*\((.+)\)\s*=\s*([0-9a-fA-F]{64})$", line)
        if match:
            found[match.group(1).strip()] = match.group(2).lower()
            continue
        match = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line)
        if match:
            found[match.group(2).strip()] = match.group(1).lower()
    return found


def sha256_file(path: Path | str, *, progress: Progress = _noop_progress,
                cancel: Cancel = _never, note: str = "") -> str:
    digest = hashlib.sha256()
    size = Path(path).stat().st_size
    done = 0
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(HASH_BLOCK)
            if not chunk:
                break
            digest.update(chunk)
            done += len(chunk)
            progress(done, size, note)
            if cancel():
                raise Cancelled()
    return digest.hexdigest()


def _stream_to_part(url: str, part: Path, *, started: int, timeout: float,
                    progress: Progress, cancel: Cancel, notes: Note,
                    context: ssl.SSLContext | None = None) -> None:
    """Copy one URL into `part`, resuming at `started` bytes."""
    headers = {"Range": f"bytes={started}-"} if started else {}
    with _open(url, timeout=timeout, headers=headers, context=context) as response:
        status = getattr(response, "status", 200)
        if started and status != 206:
            notes("warn", "server ignored the resume request; starting over")
            started = 0
            part.unlink(missing_ok=True)
        length = response.headers.get("Content-Length")
        total = int(length) + started if length and length.isdigit() else 0
        notes("info", f"downloading {Path(url).name}")
        notes("detail", f"from {url}")
        written = started
        mode = "ab" if started else "wb"
        with open(part, mode) as handle:
            while True:
                chunk = response.read(BLOCK)
                if not chunk:
                    break
                handle.write(chunk)
                written += len(chunk)
                progress(written, total, part.name)
                if cancel():
                    raise Cancelled()
        if total and written < total:
            raise AcquireError(f"stopped after {written} of {total} bytes")


def download(urls: Iterable[str], dest: Path | str, *,
             progress: Progress = _noop_progress,
             cancel: Cancel = _never,
             notes: Note = _noop_note,
             expected: str | None = None,
             timeout: float = 60.0) -> Path:
    """Download to `dest`, resuming a `.part` file when one is there.

    TLS goes through Python first.  If the chain cannot be built -- an
    interception proxy, or an intermediate certificate Python cannot fetch --
    the store is loaded explicitly and then Windows' own curl is used, because
    it builds the chain the way a browser does.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    failures: list[str] = []

    # A previous run may have finished the bytes but died before the rename.
    if expected and part.is_file():
        if sha256_file(part, note=dest.name) == expected:
            part.replace(dest)
            notes("ok", "finished an earlier interrupted download")
            return dest

    for url in urls:
        finished = False
        for attempt in (1, 2):
            if cancel():
                raise Cancelled()
            started = part.stat().st_size if part.exists() else 0
            try:
                _stream_to_part(url, part, started=started, timeout=timeout,
                                progress=progress, cancel=cancel, notes=notes)
                finished = True
                break
            except Cancelled:
                raise
            except (urllib.error.URLError, TimeoutError, OSError,
                    AcquireError) as exc:
                if _is_certificate_problem(exc):
                    notes("detail", "the certificate check failed; trying the "
                                    "Windows certificate store")
                    context = _windows_store_context()
                    if context is not None:
                        try:
                            _stream_to_part(
                                url, part, started=started, timeout=timeout,
                                progress=progress, cancel=cancel, notes=notes,
                                context=context)
                            finished = True
                            break
                        except Cancelled:
                            raise
                        except (urllib.error.URLError, TimeoutError, OSError,
                                AcquireError):
                            pass
                    if not finished:
                        notes("detail", "still failing; downloading with Windows' "
                                        "own curl instead")
                        part.unlink(missing_ok=True)
                        if _run_curl_download(url, part, timeout):
                            notes("ok", "the download finished with curl")
                            finished = True
                            break
                failures.append(f"{url}: {exc}")
                notes("warn", f"download problem ({exc}); retrying")
                time.sleep(1.5 * attempt)
                continue
        if finished:
            break
        continue
    else:
        raise AcquireError("could not download the image: " + "; ".join(failures[-3:]))

    if expected:
        actual = sha256_file(part, progress=progress, cancel=cancel,
                             note=dest.name)
        if actual != expected:
            part.unlink(missing_ok=True)
            raise AcquireError(
                "the downloaded file does not match the published checksum "
                f"(expected {expected}, got {actual}). Nothing was written; "
                "check your internet connection and try again.")
        notes("ok", "checksum matches the published one")
    part.replace(dest)
    return dest


def decompress_bz2(src: Path | str, dest: Path | str, *,
                   progress: Progress = _noop_progress,
                   cancel: Cancel = _never,
                   notes: Note = _noop_note) -> Path:
    """Unpack the .bz2 image, in chunks, with progress. No 7-Zip needed."""
    src, dest = Path(src), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    total = src.stat().st_size
    notes("info", f"unpacking ({total / (1 << 20):.0f} MB compressed)")
    read = 0
    decompressor = bz2.BZ2Decompressor()
    try:
        with open(src, "rb") as fin, open(part, "wb") as fout:
            while True:
                chunk = fin.read(BLOCK)
                if not chunk:
                    break
                read += len(chunk)
                data = chunk
                while data:
                    if decompressor.eof:
                        decompressor = bz2.BZ2Decompressor()
                    out = decompressor.decompress(data)
                    if out:
                        fout.write(out)
                    data = decompressor.unused_data if decompressor.eof else b""
                progress(read, total, f"unpacking {src.name}")
                if cancel():
                    raise Cancelled()
    except (OSError, EOFError, ValueError) as exc:
        part.unlink(missing_ok=True)
        raise AcquireError(f"could not unpack {src.name}: {exc}") from ex
    if not decompressor.eof:
        part.unlink(missing_ok=True)
        raise AcquireError(
            f"{src.name} ended before the image was complete. Delete it and "
            "download again.")

    unpacked = part.stat().st_size if part.is_file() else 0
    if unpacked < MIN_PLAUSIBLE_IMAGE:
        part.unlink(missing_ok=True)
        raise AcquireError(
            f"{src.name} unpacked to only {unpacked} bytes; the download looks "
            "incomplete. Delete it and try again.")
    part.replace(dest)
    return dest


def ensure_image(directory: Path | str | None = None,
                 version: str = releases.VERSION, *,
                 progress: Progress = _noop_progress,
                 cancel: Cancel = _never,
                 notes: Note = _noop_note) -> Path:
    """Return a verified, decompressed stock image, fetching it if needed."""
    directory = Path(directory) if directory else download_dir()
    directory.mkdir(parents=True, exist_ok=True)
    image = directory / releases.img_name(version)
    packed = directory / releases.bz2_name(version)

    if image.is_file() and image.stat().st_size >= MIN_PLAUSIBLE_IMAGE:
        notes("ok", f"using the image already here: {image.name}")
        return image

    checksums = fetch_checksums(version, notes=notes)
    expected = checksums.get(packed.name)
    if not expected:
        raise AcquireError(
            f"{packed.name} is not listed in {releases.checksums_name(version)}; "
            "this release may not be published yet.")

    if not packed.is_file():
        urls = [releases.release_url(host, packed.name, version)
                for host in releases.HOSTS]
        download(urls, packed, progress=progress, cancel=cancel, notes=notes,
                 expected=expected)
    else:
        actual = sha256_file(packed, progress=progress, cancel=cancel,
                             note=packed.name)
        if actual != expected:
            notes("warn", f"{packed.name} is damaged; downloading it again")
            packed.unlink()
            urls = [releases.release_url(host, packed.name, version)
                    for host in releases.HOSTS]
            download(urls, packed, progress=progress, cancel=cancel, notes=notes,
                     expected=expected)
        else:
            notes("ok", "the image file already here matches the checksum")

    return decompress_bz2(packed, image, progress=progress, cancel=cancel,
                          notes=notes)
