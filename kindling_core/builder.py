"""Turn a stock OPNsense image into a JSON-driven installer.

Adapted from kindling's `build/make_installer.py` (see provenance.json).  The
image bytes are produced by exactly the same steps as upstream: `/etc/rc` is
replaced by a one-boot loader, the old hook paths are patched when a prepared
image is used, and INSTALL.SH / APPLY.PY / DEPLOY.JSN plus the original `/etc/rc`
are written into the EFI partition with the built-in FAT32 writer.

What is different here is only the plumbing: progress callbacks instead of
prints, a refusal to build from an image that is already an installer, a
refusal to overwrite an existing file unless asked, and a sidecar copy of the
profile next to the output so a finished image can be checked later.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import fat32, profile, ufs2
from .errors import BuildError, Cancelled

ASSETS = Path(__file__).resolve().with_name("assets")

# /etc/rc exists in every stock image and execs the real OPNsense rc; the
# loader replaces it for one boot.  The old hook paths are patched too when a
# previously prepared image (one that already carries them) is used.
RC_PATH = "/etc/rc"
SCRIPT_PATH = "/root/install-to-disk.sh"
HOOK_PATH = "/usr/local/etc/rc.syshook.d/early/10-install"
RC_BACKUP = "RCORIG.BIN"
VERSION_PATH = "/usr/local/opnsense/version/core"
LOADER_MARKER = b"kindling-loader"
COPY_BLOCK = 8 << 20
HASH_BLOCK = 8 << 20
SPARE_BYTES = 256 << 20

STAGE2 = """#!/bin/sh
# kindling-loader: runs the JSON installer from this stick's EFI payload.
# It replaces /etc/rc for one boot; the installer puts the original back.
echo "stage2: begin" > /dev/console
ESP=""
d=$(glabel status 2>/dev/null | awk '$1 ~ /^ufs\\// {print $3; exit}')
d=$(printf '%s\\n' "$d" | sed -e 's|^/dev/||' -e 's|p[0-9][0-9]*$||')
[ -n "$d" ] && [ -c "/dev/${d}p1" ] && fstyp -s "/dev/${d}p1" >/dev/null 2>&1 && ESP="/dev/${d}p1"
if [ -z "$ESP" ]; then
  for x in $(sysctl -n kern.disks); do
    [ -c "/dev/${x}p1" ] || continue
    mkdir -p /mnt/esp
    mount -t msdosfs -o ro "/dev/${x}p1" /mnt/esp 2>/dev/null || continue
    if [ -f /mnt/esp/INSTALL.SH ] || [ -f /mnt/esp/install.sh ]; then
      umount /mnt/esp; ESP="/dev/${x}p1"; break
    fi
    umount /mnt/esp
  done
fi
[ -n "$ESP" ] || { echo "stage2: no ESP found" > /dev/console; exit 1; }
echo "stage2: esp=$ESP" > /dev/console
mount -u -w / 2>/dev/null || true
mkdir -p /mnt/esp
mount -t msdosfs "$ESP" /mnt/esp || mount -t msdosfs -o ro "$ESP" /mnt/esp || { echo "stage2: mount failed" > /dev/console; exit 1; }
for f in /mnt/esp/install.sh /mnt/esp/INSTALL.SH; do
  [ -f "$f" ] && exec /bin/sh "$f"
done
echo "stage2: install.sh missing" > /dev/console
exit 1
"""

HOOK = b"#!/bin/sh\nexec /bin/sh /root/install-to-disk.sh\n"

Progress = Callable[[int, int, str], None]
Note = Callable[[str, str], None]
Cancel = Callable[[], bool]


def _noop_progress(done: int, total: int, note: str) -> None:
    pass


def _noop_note(level: str, text: str) -> None:
    pass


def _never() -> bool:
    return False


def _check_cancel(cancel: Cancel) -> None:
    if cancel():
        raise Cancelled()


@dataclass(frozen=True)
class ImageVersion:
    """What the image says it is. Both fields are None when we cannot tell."""

    version: str | None = None
    arch: str | None = None
    error: str | None = None
    installer: bool = False

    @property
    def usable(self) -> bool:
        return self.version is not None


def read_version(image: Path | str) -> ImageVersion:
    """Read the OPNsense version out of a stock image, without mounting it.

    All OPNsense images carry `/usr/local/opnsense/version/core`, a small JSON
    file with CORE_ABI and CORE_ARCH, so a file chosen by hand can be checked
    against the version this build is tested on.
    """
    try:
        with ufs2.open_image(Path(image)) as fs:
            entry = fs.lookup(VERSION_PATH)
            if not entry.is_file:
                return ImageVersion(error=f"{VERSION_PATH} is not a file")
            raw = fs.read(entry).decode("utf-8", "replace")
    except (ufs2.UFS2Error, struct.error, OSError) as exc:
        return ImageVersion(error=f"not an OPNsense disk image ({exc})")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return ImageVersion(error=f"{VERSION_PATH} is not JSON ({exc})")
    version = str(data.get("CORE_ABI") or "").strip() or None
    arch = str(data.get("CORE_ARCH") or "").strip() or None
    if version is None:
        return ImageVersion(arch=arch, error="no CORE_ABI in the version file")
    return ImageVersion(version=version, arch=arch, installer=_carries_installer(Path(image)))


def _carries_installer(image: Path) -> bool:
    """True when this file is a kindling installer, not a stock OPNsense image.

    A finished installer still reports the OPNsense version -- the version file
    is the stock one -- so the marker has to be looked for separately, or the
    wizard offers to build an installer out of an installer.
    """
    try:
        with ufs2.open_image(image) as fs:
            entry = fs.lookup(RC_PATH)
            if not entry.is_file:
                return False
            return LOADER_MARKER in fs.read(entry)
    except (ufs2.UFS2Error, struct.error, OSError):
        return False


@dataclass
class BuildResult:
    """What a build (or a check) produced."""

    output: Path
    sha256: str
    manifest: Path | None
    profile: Path | None
    base_sha256: str
    rc_orig_sha256: str
    esp_offset: int
    payload: tuple[str, ...]

    def describe(self) -> str:
        return f"{self.output.name}: {self.sha256}"


def pad(data: bytes, size: int, what: str) -> bytes:
    if len(data) > size:
        raise BuildError(
            f"{what} needs {len(data)} bytes but the file on the image is only "
            f"{size} bytes. Growing a UFS file is not supported; this image "
            f"cannot be used with kindling.")
    return data + b"#" * (size - len(data))


def sha256(path: Path | str, *, progress: Progress = _noop_progress,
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
            _check_cancel(cancel)
    return digest.hexdigest()


def patch(image: Path, entry: ufs2.Entry, payload: bytes, what: str) -> None:
    with open(image, "r+b") as handle:
        handle.seek(entry.offset)
        handle.write(payload)
    with open(image, "rb") as handle:
        handle.seek(entry.offset)
        if handle.read(len(payload)) != payload:
            raise BuildError(f"{what}: the write did not stick at {entry.offset}")


def esp_files(deploy: Path) -> list[tuple[str, Path]]:
    # 8.3 names keep the FAT writer and the stage-2 lookups simple.
    return [("INSTALL.SH", ASSETS / "install.sh"),
            ("APPLY.PY", ASSETS / "apply-deploy.py"),
            ("DEPLOY.JSN", Path(deploy))]


def copy_with_progress(src: Path, dest: Path, *,
                       progress: Progress = _noop_progress,
                       cancel: Cancel = _never) -> None:
    total = src.stat().st_size
    done = 0
    with open(src, "rb") as fin, open(dest, "wb") as fout:
        while True:
            chunk = fin.read(COPY_BLOCK)
            if not chunk:
                break
            fout.write(chunk)
            done += len(chunk)
            progress(done, total, dest.name)
            if cancel():
                fout.close()
                dest.unlink(missing_ok=True)
                raise Cancelled()
    try:
        shutil.copystat(src, dest)
    except OSError:
        pass


def _open_fs(image: Path) -> tuple[ufs2.UFS2, ufs2.Entry, bytes,
                                   ufs2.Entry | None, ufs2.Entry | None]:
    fs = ufs2.open_image(image)
    try:
        rc = fs.lookup(RC_PATH)
        if not rc.is_file:
            raise BuildError(f"{RC_PATH} is not a regular file in {image.name}")
        rc_orig = fs.read(rc)
        script = hook = None
        try:
            script = fs.lookup(SCRIPT_PATH)
            hook = fs.lookup(HOOK_PATH)
        except ufs2.UFS2Error:
            pass
        return fs, rc, rc_orig, script, hook
    except Exception:
        fs.close()
        raise


def build(base: Path | str, output: Path | str, deploy: Path | str, *,
          overwrite: bool = False,
          dry_run: bool = False,
          verify_only: bool = False,
          progress: Progress = _noop_progress,
          notes: Note = _noop_note,
          cancel: Cancel = _never) -> BuildResult:
    """Build `output` from the stock image `base` using the profile `deploy`."""
    base, output, deploy = Path(base), Path(output), Path(deploy)

    if not base.is_file():
        raise BuildError(f"the image file is missing: {base}")
    for name, src in esp_files(deploy):
        if not src.is_file():
            raise BuildError(f"kindling is missing its own file {src} ({name})")

    try:
        parsed = profile.load(deploy)
        profile.check(parsed)
    except profile.ProfileError as exc:
        raise BuildError(f"settings not accepted: {exc}") from None
    except ValueError as exc:
        raise BuildError(f"{deploy.name} is not valid JSON: {exc}") from None

    writing = not (dry_run or verify_only)
    if writing and output.resolve() == base.resolve():
        raise BuildError("the output would overwrite the original image")
    if writing and output.exists() and not overwrite:
        raise BuildError(f"{output} is already here; choose another name or "
                         f"let kindling replace it")

    try:
        fs, rc, rc_orig, script, hook = _open_fs(base)
    except (ufs2.UFS2Error, struct.error) as exc:
        raise BuildError(
            f"{base.name} is not an OPNsense disk image kindling understands "
            f"({exc}). Choose the .img file from the OPNsense 'vga' download.") from None
    try:
        if not verify_only and LOADER_MARKER in rc_orig:
            raise BuildError(
                f"{base.name} is already a kindling installer. Choose the "
                f"original OPNsense download instead -- building from an "
                f"installer would lose the real /etc/rc.")
        esp = ufs2.esp_partition(base)
        candidates = [(RC_PATH, rc)]
        if script is not None:
            candidates.append((SCRIPT_PATH, script))
        if hook is not None:
            candidates.append((HOOK_PATH, hook))
        for name, entry in candidates:
            if entry.size > fs.bsize:
                raise BuildError(
                    f"{name} spans {entry.size} bytes, more than one UFS2 block "
                    f"({fs.bsize}); in-place patching would corrupt the image")
        loader = pad(STAGE2.encode(), rc.size, "rc loader")
        hook_payload = pad(HOOK, hook.size, "10-install hook") if hook else b""

        info = read_version(base)
        if info.usable:
            notes("info", f"OPNsense {info.version} ({info.arch or '?'})")
        else:
            notes("warn", f"OPNsense version unknown ({info.error})")
        notes("detail", f"base image : {base.name} ({base.stat().st_size} bytes)")
        if not verify_only:
            notes("detail", f"/etc/rc    : {rc.size} bytes, original saved as {RC_BACKUP}")
            if script is not None:
                notes("detail", f"stage-2    : {SCRIPT_PATH} ({script.size} bytes)")
            if hook is not None:
                notes("detail", f"hook       : {HOOK_PATH} ({hook.size} bytes)")
        notes("detail", f"EFI part   : p{esp.index} at {esp.start:#x}")

        if verify_only:
            _check_cancel(cancel)
            problems: list[str] = []
            if fs.read(rc) != loader:
                problems.append(f"{RC_PATH} does not carry the kindling loader")
            if script is not None and fs.read(script) != pad(
                    STAGE2.encode(), script.size, "stage-2 loader"):
                problems.append(f"{SCRIPT_PATH} is not the kindling loader")
            if hook is not None and fs.read(hook) != hook_payload:
                problems.append(f"{HOOK_PATH} is not the kindling hook")
            with fat32.FAT32(base, esp.start) as volume:
                for name, src in esp_files(deploy):
                    if volume.read_file(name) != src.read_bytes():
                        problems.append(f"{name} on the stick differs from this app's copy")
                backup = volume.read_file(RC_BACKUP) or b""
                if LOADER_MARKER in backup or not backup.startswith(b"#!/bin/sh"):
                    problems.append(f"{RC_BACKUP} does not hold the original /etc/rc")
            if problems:
                raise BuildError("; ".join(problems))
            notes("ok", "this file is a complete kindling installer")
            return BuildResult(
                output=base, sha256="", manifest=None, profile=None,
                base_sha256="", rc_orig_sha256=hashlib.sha256(rc_orig).hexdigest(),
                esp_offset=esp.start,
                payload=tuple(name for name, _ in esp_files(deploy)))
    finally:
        fs.close()

    if dry_run:
        for name, src in esp_files(deploy):
            notes("info", f"would copy {name} ({src.stat().st_size} bytes)")
        notes("info", "dry run; nothing was written")
        return BuildResult(output=output, sha256="", manifest=None, profile=None,
                           base_sha256="", rc_orig_sha256="",
                           esp_offset=esp.start, payload=())

    base_size = base.stat().st_size
    output.parent.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(output.parent).free
    if free < base_size + SPARE_BYTES:
        raise BuildError(
            f"not enough room in {output.parent}: the image is "
            f"{base_size / (1 << 30):.1f} GB and only "
            f"{free / (1 << 30):.1f} GB is free.")

    _check_cancel(cancel)
    notes("info", f"making {output.name} from {base.name}")
    try:
        copy_with_progress(base, output, progress=progress, cancel=cancel)
    except Cancelled:
        raise
    except OSError as exc:
        output.unlink(missing_ok=True)
        raise BuildError(f"could not write {output}: {exc}") from None

    try:
        fs, rc, rc_orig, script, hook = _open_fs(output)
    except (ufs2.UFS2Error, struct.error) as exc:
        output.unlink(missing_ok=True)
        raise BuildError(f"the copied image could not be read back: {exc}") from None
    try:
        _check_cancel(cancel)
        patch(output, fs.lookup(RC_PATH), loader, "rc loader")
        notes("ok", "prepared the boot files")
        notes("detail", f"wrote the loader over {RC_PATH}")
        if script is not None:
            patch(output, fs.lookup(SCRIPT_PATH),
                  pad(STAGE2.encode(), script.size, "stage-2 loader"),
                  "stage-2 loader")
            notes("detail", "updated the old stage-2 script")
        if hook is not None:
            patch(output, fs.lookup(HOOK_PATH), hook_payload, "10-install hook")
    finally:
        fs.close()

    _check_cancel(cancel)
    with fat32.FAT32(output, esp.start) as volume:
        volume.write_file(RC_BACKUP, rc_orig)
        for name, src in esp_files(deploy):
            volume.write_file(name, src.read_bytes())
        volume.flush()
        for name, src in esp_files(deploy):
            if volume.read_file(name) != src.read_bytes():
                raise BuildError(f"the EFI partition did not keep {name}")
            notes("detail", f"copied {name} to the EFI partition")
        if volume.read_file(RC_BACKUP) != rc_orig:
            raise BuildError(f"the EFI partition did not keep {RC_BACKUP}")

    _check_cancel(cancel)
    notes("info", "checking the finished image")
    digest = sha256(output, progress=progress, cancel=cancel, note=output.name)

    manifest = {
        "base": base.name,
        "base_sha256": sha256(base),
        "output": output.name,
        "output_sha256": digest,
        "rc_offset": rc.offset,
        "rc_size": rc.size,
        "stage2_offset": script.offset if script else None,
        "stage2_size": script.size if script else None,
        "hook_offset": hook.offset if hook else None,
        "hook_size": hook.size if hook else None,
        "esp_offset": esp.start,
        "payload": [name for name, _ in esp_files(deploy)],
    }
    manifest_path = output.with_suffix(".json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n",
                             encoding="utf-8", newline="\n")

    sidecar = output.with_suffix(".deploy.json")
    sidecar.write_text(json.dumps(parsed, indent=2) + "\n",
                       encoding="utf-8", newline="\n")

    notes("ok", f"saved: {output}")
    notes("ok", f"sha256: {digest}")
    notes("detail", f"details saved in {manifest_path.name}")

    return BuildResult(output=output, sha256=digest, manifest=manifest_path,
                       profile=sidecar,
                       base_sha256=manifest["base_sha256"],
                       rc_orig_sha256=hashlib.sha256(rc_orig).hexdigest(),
                       esp_offset=esp.start,
                       payload=tuple(manifest["payload"]))
