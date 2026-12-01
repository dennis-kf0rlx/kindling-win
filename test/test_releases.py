"""Release names, URLs and the "wrong download" check."""
from __future__ import annotations

from kindling_core import releases


def test_names() -> None:
    assert releases.img_name() == "OPNsense-26.7-vga-amd64.img"
    assert releases.bz2_name() == "OPNsense-26.7-vga-amd64.img.bz2"
    assert releases.checksums_name() == "OPNsense-26.7-checksums-amd64.sha256"


def test_url_has_no_double_slash() -> None:
    url = releases.release_url("https://example.invalid/releases/", "a.img")
    assert url == "https://example.invalid/releases/26.7/a.img"


def test_primary_host_is_first() -> None:
    assert releases.HOSTS[0] == releases.PRIMARY
    assert releases.PRIMARY.startswith("https://")


def test_rejects_other_flavours() -> None:
    assert releases.look_alike("OPNsense-26.7-nano-amd64.img.bz2")
    assert releases.look_alike("OPNsense-26.7-serial-amd64.img.bz2")
    assert releases.look_alike("OPNsense-26.7-dvd-amd64.iso.bz2")


def test_accepts_the_vga_image_and_unrelated_names() -> None:
    assert releases.look_alike("OPNsense-26.7-vga-amd64.img") is None
    assert releases.look_alike("my-backup.img") is None
    assert releases.look_alike("OPNsense-26.7-vga-amd64.img.bz2") is None
