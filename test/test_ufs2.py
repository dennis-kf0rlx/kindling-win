"""Unit tests for the UFS2/GPT reader and the builder.

The real-image tests are skipped unless build/usb-base.img exists.
"""
from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kindling_core import ufs2  # noqa: E402

IMAGE = ROOT / "build" / "usb-base.img"


def test_guid_format() -> None:
    raw = bytes.fromhex("28 73 2a c1 1f f8 d2 11 ba 4b 00 a0 c9 3e c9 3b")
    assert ufs2._guid(raw) == "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"


def test_gpt_synthetic(tmp_path: Path) -> None:
    img = tmp_path / "gpt.img"
    data = bytearray(8192)
    header = bytearray(92)
    header[:8] = b"EFI PART"
    struct.pack_into("<QII", header, 72, 2, 4, 128)  # entries LBA, count, size
    data[512:512 + 92] = header
    entry = bytearray(128)
    entry[:16] = bytes.fromhex("28 73 2a c1 1f f8 d2 11 ba 4b 00 a0 c9 3e c9 3b")
    struct.pack_into("<QQ", entry, 32, 1, 9)
    entry[56:56 + 8] = "ESP".encode("utf-16-le")
    data[1024:1024 + 128] = entry
    img.write_bytes(data)
    parts = ufs2.gpt_partitions(img)
    assert len(parts) == 1
    assert parts[0].index == 1
    assert parts[0].start == 512
    assert parts[0].type_guid == ufs2.GPT_ESP


@pytest.mark.skipif(not IMAGE.is_file(), reason="no stock image available")
def test_real_image_lookup() -> None:
    with ufs2.open_image(IMAGE) as fs:
        script = fs.lookup("/root/install-to-disk.sh")
        hook = fs.lookup("/usr/local/etc/rc.syshook.d/early/10-install")
        assert script.is_file and script.mode & 0o111
        assert hook.is_file
        assert script.size > 500
        assert hook.size > 40
        assert fs.read(hook).startswith(b"#!/bin/sh")
    esp = ufs2.esp_partition(IMAGE)
    assert esp.index == 1


@pytest.mark.skipif(not IMAGE.is_file(), reason="no stock image available")
def test_builder_dry_run_writes_nothing(tmp_path: Path) -> None:
    from kindling_core import builder

    result = builder.build(IMAGE, tmp_path / "out.img",
                           ROOT / "kindling_core" / "assets" / "deploy.json",
                           dry_run=True)
    assert not (tmp_path / "out.img").exists()
    assert result.payload == ()


@pytest.mark.skipif(not IMAGE.is_file(), reason="no stock image available")
def test_real_image_carries_its_version() -> None:
    from kindling_core import builder

    info = builder.read_version(IMAGE)
    assert info.usable, info.error
    assert info.arch == "amd64"
