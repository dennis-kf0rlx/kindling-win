"""Which OPNsense release we know how to turn into an installer, and where from.

Only the "vga" (amd64) image works: the nano, serial and dvd images have a
different layout and are rejected before anything is downloaded.

The download host is OPNsense's own package server, which serves the image, the
`-checksums-amd64.sha256` file and the signing key from the same directory.  The
mirrors below are used only when the primary host cannot be reached.
"""
from __future__ import annotations

VERSION = "26.7"

PRIMARY = "https://pkg.opnsense.org/releases"
MIRRORS = (
    "https://mirror.ams1.nl.leaseweb.net/opnsense/releases",
    "https://mirror.mtl2.ca.leaseweb.net/opnsense/releases",
    "https://mirrors.dotsrc.org/opnsense/releases",
)
HOSTS = (PRIMARY,) + MIRRORS

FLAVOURS = ("vga", "nano", "serial", "dvd")


def bz2_name(version: str = VERSION) -> str:
    return f"OPNsense-{version}-vga-amd64.img.bz2"


def img_name(version: str = VERSION) -> str:
    return f"OPNsense-{version}-vga-amd64.img"


def checksums_name(version: str = VERSION) -> str:
    return f"OPNsense-{version}-checksums-amd64.sha256"


def release_url(host: str, filename: str, version: str = VERSION) -> str:
    return f"{host.rstrip('/')}/{version}/{filename}"


def look_alike(name: str) -> str | None:
    """Return a rejection reason when a filename is an OPNsense image we cannot use."""
    lowered = name.lower()
    if "opnsense" not in lowered:
        return None
    for flavour in FLAVOURS:
        marker = f"-{flavour}-"
        if marker in lowered and flavour != "vga":
            return (f"{name} is the {flavour} build. Kindling needs the "
                    f"'vga' image (a full disk image for a normal PC).")
    return None
