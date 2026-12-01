"""Check that a build on this machine produces the same image as the reference.

The reference hash below was produced by the Linux build of kindling 3da318d
from the official OPNsense 26.7 vga image, and reproduced by the Windows build.
It is the acceptance test for kindling-win: same input, same profile, same
bytes.

    python tools/check_golden.py --base OPNsense-26.7-vga-amd64.img \
        --deploy assets/deploy.json
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kindling_core import builder  # noqa: E402

GOLDEN = "65fa63cb7285e83bc7e394d796b5c4e3b3d689d44d6c158688e3ced6a01297a8"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--deploy", type=Path,
                        default=ROOT / "kindling_core" / "assets" / "deploy.json")
    parser.add_argument("--expected", default=GOLDEN)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    scratch = None
    output = args.output
    if output is None:
        scratch = tempfile.TemporaryDirectory(prefix="kindling-golden-")
        output = Path(scratch.name) / "installer.img"

    result = builder.build(args.base, output, args.deploy, overwrite=True,
                           notes=lambda level, text: print(f"[{level}] {text}"))
    print(f"built   : {result.sha256}")
    print(f"expected: {args.expected}")
    if result.sha256 != args.expected:
        print("MISMATCH: this build is not the reference image")
        return 1
    print("OK: byte-identical to the reference build")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
