"""Fail the build if a compiled binary sneaks into the repository.

This project is source-only on purpose: an unsigned packed .exe is exactly the
kind of file Windows Defender treats as suspicious, and a checked-in image would
bloat the repository and duplicate OPNsense's own downloads.

    python tools/no_binaries.py            # check the files git tracks
    python tools/no_binaries.py --all      # check the working tree too
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BANNED_SUFFIXES = {
    ".exe", ".dll", ".pyd", ".so", ".dylib", ".com", ".msi", ".msix", ".appx",
    ".whl", ".egg", ".pyc", ".pyo", ".class", ".jar", ".o", ".a", ".lib",
    ".img", ".iso", ".bz2", ".zip", ".7z", ".rar", ".cab",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".webp"}
MAGIC = (b"MZ", b"\x7fELF", b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe",
         b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"PK\x03\x04",
         b"\x1f\x8b", b"BZh")


def tracked() -> list[Path]:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"],
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    names = [name for name in out.decode("utf-8", "replace").split("\0") if name]
    return [ROOT / name for name in names]


def walk() -> list[Path]:
    skip = {".git", "__pycache__", ".pytest_cache", ".venv", "build", "dist"}
    return [path for path in ROOT.rglob("*")
            if path.is_file() and not (set(path.relative_to(ROOT).parts) & skip)]


def looks_binary(path: Path) -> str | None:
    if path.suffix.lower() in IMAGE_SUFFIXES:
        return None
    if path.suffix.lower() in BANNED_SUFFIXES:
        return f"forbidden file type {path.suffix}"
    try:
        head = path.open("rb").read(8192)
    except OSError as exc:
        return f"cannot read: {exc}"
    if b"\0" in head:
        return "contains NUL bytes (a compiled or packed file)"
    for magic in MAGIC:
        if head.startswith(magic):
            return f"starts with the binary signature {magic!r}"
    return None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true",
                        help="scan every file, not just the ones git tracks")
    parser.add_argument("--root", type=Path, default=None,
                        help="scan another directory (used by the tests)")
    args = parser.parse_args(argv)

    global ROOT
    if args.root:
        ROOT = args.root.resolve()

    files = walk() if (args.all or args.root) else tracked()
    if not files and not args.root:
        print("no tracked files (not a git checkout?)", file=sys.stderr)
        return 2
    problems = [(path, reason) for path in files
                for reason in [looks_binary(path)] if reason]
    for path, reason in problems:
        print(f"binary in the repository: {path.relative_to(ROOT)} -- {reason}")
    if problems:
        print(f"{len(problems)} problem(s). This repository ships source only.")
        return 1
    print(f"checked {len(files)} files: no compiled binaries")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
