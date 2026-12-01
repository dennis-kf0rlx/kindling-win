"""FAT32 writer tests.

The image is created with mkfs.fat when available (CI installs dosfstools);
otherwise the test is skipped so Windows contributors can still run the suite.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kindling_core import fat32  # noqa: E402


def test_short_name_validation() -> None:
    assert fat32.short_name("install.sh") == b"INSTALL SH "
    assert fat32.short_name("deploy.jsn") == b"DEPLOY  JSN"
    with pytest.raises(ValueError):
        fat32.short_name("apply-deploy.py")
    with pytest.raises(ValueError):
        fat32.short_name("deploy.json")


@pytest.fixture()
def fat_image(tmp_path: Path) -> Path:
    if not shutil.which("mkfs.fat"):
        pytest.skip("mkfs.fat not installed")
    image = tmp_path / "esp.img"
    with image.open("wb") as handle:
        handle.truncate(40 * 1024 * 1024)
    subprocess.run(["mkfs.fat", "-F", "32", "-n", "ESP", str(image)],
                   check=True, capture_output=True)
    return image


def test_write_read_roundtrip(fat_image: Path) -> None:
    payload = {
        "INSTALL.SH": b"#!/bin/sh\necho hello\n",
        "APPLY.PY": b"print('apply')\n",
        "DEPLOY.JSN": b'{"lan": {"ip": "192.168.77.1"}}\n',
    }
    with fat32.FAT32(fat_image) as volume:
        for name, data in payload.items():
            volume.write_file(name, data)
        volume.flush()
        for name, data in payload.items():
            assert volume.read_file(name) == data
        assert set(volume.list()) >= set(payload)


def test_overwrite_existing_file(fat_image: Path) -> None:
    with fat32.FAT32(fat_image) as volume:
        volume.write_file("INSTALL.SH", b"one")
        volume.flush()
        volume.write_file("INSTALL.SH", b"two" * 2000)
        volume.flush()
        assert volume.read_file("INSTALL.SH") == b"two" * 2000


def test_fat_stays_consistent(fat_image: Path) -> None:
    if not shutil.which("fsck.fat"):
        pytest.skip("fsck.fat not installed")
    with fat32.FAT32(fat_image) as volume:
        volume.write_file("INSTALL.SH", b"#!/bin/sh\n")
        volume.write_file("DEPLOY.JSN", b"{}")
        volume.flush()
    result = subprocess.run(["fsck.fat", "-n", str(fat_image)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
