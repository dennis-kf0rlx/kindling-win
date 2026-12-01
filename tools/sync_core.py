"""Copy the shared parts of kindling from an upstream checkout.

The files kindling-win shares with kindling must stay byte-identical, otherwise
the Windows build could produce a different image than the Linux build.  This
script copies them, records their hashes in `kindling_core/provenance.json`, and
tells you when the hand-adapted files need a second look.

    python tools/sync_core.py --source ../opnsense-live
    python tools/sync_core.py --source ../opnsense-live --check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROVENANCE = ROOT / "kindling_core" / "provenance.json"

COPIES = {
    "kindling_core/fat32.py": "build/fat32.py",
    "kindling_core/ufs2.py": "build/ufs2.py",
    "kindling_core/assets/install.sh": "assets/install.sh",
    "kindling_core/assets/apply-deploy.py": "assets/apply-deploy.py",
    "kindling_core/assets/deploy.schema.json": "assets/deploy.schema.json",
    "kindling_core/assets/deploy.json": "assets/deploy.json",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def upstream_commit(source: Path) -> tuple[str, str]:
    try:
        commit = subprocess.run(["git", "-C", str(source), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
        subject = subprocess.run(["git", "-C", str(source), "log", "-1", "--pretty=%s"],
                                 capture_output=True, text=True, check=True).stdout.strip()
        return commit, subject
    except (OSError, subprocess.CalledProcessError):
        return "unknown", "unknown"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, required=True,
                        help="checkout of the upstream kindling repository")
    parser.add_argument("--check", action="store_true",
                        help="report differences, change nothing")
    args = parser.parse_args(argv)

    source = args.source.expanduser().resolve()
    if not (source / "build" / "make_installer.py").is_file():
        print(f"{source} does not look like a kindling checkout", file=sys.stderr)
        return 2

    data = json.loads(PROVENANCE.read_text(encoding="utf-8"))
    differences = 0
    for local_name, upstream_name in COPIES.items():
        local = ROOT / local_name
        upstream = source / upstream_name
        if not upstream.is_file():
            print(f"missing upstream file: {upstream}", file=sys.stderr)
            return 2
        if not local.is_file() or local.read_bytes() != upstream.read_bytes():
            differences += 1
            print(f"differs: {local_name}")
            if not args.check:
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(upstream, local)
                print(f"  copied from {upstream_name}")

    if args.check:
        print(f"{differences} file(s) differ from {source}")
        return 1 if differences else 0

    commit, subject = upstream_commit(source)
    data["commit"], data["commit_subject"] = commit, subject
    for local_name, upstream_name in COPIES.items():
        entry = data["files"].setdefault(local_name, {})
        entry["upstream_path"] = upstream_name
        entry["sha256"] = sha256(ROOT / local_name)
    derived = data.get("derived", {})
    if "kindling_core/builder.py" in derived:
        source_file = source / derived["kindling_core/builder.py"]["upstream_path"]
        if source_file.is_file():
            fresh = sha256(source_file)
            if fresh != derived["kindling_core/builder.py"].get("upstream_sha256"):
                print("note: upstream make_installer.py changed; re-read "
                      "kindling_core/builder.py against it before trusting a build")
                derived["kindling_core/builder.py"]["upstream_sha256"] = fresh
    PROVENANCE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"provenance updated for {commit} ({subject})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
