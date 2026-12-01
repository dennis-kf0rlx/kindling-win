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


def cache_root() -> Path:
    """Where downloads and logs live. Inside the user profile on Windows."""
    override = os.environ.get("KINDLING_CACHE")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "kindling"
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "kindling"


def image_dir() -> Path:
    return cache_root() / "images"


def _open(url: str, *, timeout: float, headers: dict[str, str] | None = None):
    request = urllib.request.Request(url)
    request.add_header("User-Agent", USER_AGENT)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    return urllib.request.urlopen(request, timeout=timeout)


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
            last = exc
            notes("warn", f"checksum list unavailable from {host}: {exc}")
            continue
        checksums = parse_checksums(text)
        if checksums:
            notes("ok", f"checksum list from {host}")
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


def download(urls: Iterable[str], dest: Path | str, *,
             progress: Progress = _noop_progress,
             cancel: Cancel = _never,
             notes: Note = _noop_note,
             expected: str | None = None,
             timeout: float = 60.0) -> Path:
    """Download to `dest`, resuming a `.part` file when one is there."""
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
        for attempt in (1, 2):
            if cancel():
                raise Cancelled()
            started = part.stat().st_size if part.exists() else 0
            headers = {"Range": f"bytes={started}-"} if started else {}
            try:
                with _open(url, timeout=timeout, headers=headers) as response:
                    status = getattr(response, "status", 200)
                    if started and status != 206:
                        notes("warn", "server ignored the resume request; starting over")
                        started = 0
                        part.unlink(missing_ok=True)
                    length = response.headers.get("Content-Length")
                    total = int(length) + started if length and length.isdigit() else 0
                    notes("info", f"downloading {url}")
                    written = started
                    mode = "ab" if started else "wb"
                    with open(part, mode) as handle:
                        while True:
                            chunk = response.read(BLOCK)
                            if not chunk:
                                break
                            handle.write(chunk)
                            written += len(chunk)
                            progress(written, total, dest.name)
                            if cancel():
                                raise Cancelled()
                    if total and written < total:
                        raise AcquireError(
                            f"stopped after {written} of {total} bytes")
            except Cancelled:
                raise
            except (urllib.error.URLError, TimeoutError, OSError,
                    AcquireError) as exc:
                failures.append(f"{url}: {exc}")
                notes("warn", f"download problem ({exc}); retrying")
                time.sleep(1.5 * attempt)
                continue
            break
        else:
            continue
        break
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
    notes("info", f"unpacking {src.name} ({total / (1 << 20):.0f} MB compressed)")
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
    directory = Path(directory) if directory else image_dir()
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
