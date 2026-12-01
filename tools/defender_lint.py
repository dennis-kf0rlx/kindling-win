"""Fail the build if the app starts doing things antivirus software hates.

kindling-win is meant to be boring: read the internet, write files in the user's
own folders, start Rufus.  The checks below catch the patterns that get an
unsigned script quarantined -- raw disk handles, self-elevation, download-and-
execute, silent package installs, and ctypes outside the one file that needs it.

    python tools/defender_lint.py
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CTYPES_ALLOWED = {Path("app/dpi.py")}
SCAN_SUFFIXES = {".py", ".cmd", ".bat", ".ps1", ".pyw"}

RULES = [
    (r"\bPhysicalDrive\d", "raw disk access looks like a wiper"),
    (r"\bDeviceIoControl\b", "raw device control looks like a wiper"),
    (r"\bFSCTL_[A-Z_]+", "volume locking looks like a wiper"),
    (r"\bShellExecuteW?\b", "starting programs elevated is a malware pattern"),
    (r"\brunas\b", "self-elevation is a malware pattern"),
    (r"ExecutionPolicy\s+Bypass", "bypassing PowerShell policy is a malware pattern"),
    (r"\bInvoke-Expression\b|\biex\b", "download-and-execute is a malware pattern"),
    (r"\bpip\s+install\b", "installing packages at run time is not allowed"),
    (r">\s*nul\s*2>&1.*curl|curl.*\|\s*(sh|bash)", "piping a download into a shell"),
    (r"__import__\(['\"]ctypes", "dynamic ctypes import"),
]


def scan_text(text: str, rules=RULES) -> list[str]:
    hits = []
    for pattern, why in rules:
        for match in re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE):
            line = text.count("\n", 0, match.start()) + 1
            hits.append(f"line {line}: {match.group(0).strip()!r} -- {why}")
    return hits


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--all", action="store_true",
                        help="also scan test fixtures (they deliberately contain hits)")
    args = parser.parse_args(argv)

    root = (args.root or ROOT).resolve()
    # Only the code that ships to users is judged: the linter itself, the tests
    # and the docs talk about these patterns on purpose.
    roots = [root / "app", root / "kindling_core"]
    files = [path for directory in roots if directory.is_dir()
             for path in sorted(directory.rglob("*")) if path.is_file()]
    files += sorted(p for p in root.glob("*.cmd") if p.is_file())
    files += sorted(p for p in root.glob("*.ps1") if p.is_file())

    problems: list[str] = []
    checked = 0
    for path in files:
        relative = path.relative_to(root)
        if path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        if "__pycache__" in relative.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        checked += 1
        for hit in scan_text(text):
            problems.append(f"{relative}: {hit}")
        if "import ctypes" in text or "from ctypes" in text:
            if relative not in CTYPES_ALLOWED:
                problems.append(f"{relative}: ctypes is only allowed in app/dpi.py")

    for problem in problems:
        print(f"defender-lint: {problem}")
    if problems:
        print(f"{len(problems)} problem(s): this app is supposed to look boring.")
        return 1
    print(f"checked {checked} script(s): nothing antivirus-hostile")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
