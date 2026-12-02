"""The builder's guards, without needing a 2 GB image."""
from __future__ import annotations

from pathlib import Path

import pytest

from kindling_core import builder
from kindling_core.errors import BuildError

SAMPLE = Path(__file__).resolve().parent.parent / "kindling_core" / "assets" / "deploy.json"


def _dummy_base(tmp_path: Path) -> Path:
    base = tmp_path / "base.img"
    base.write_bytes(b"\0" * 4096)
    return base


def _bad_profile(tmp_path: Path) -> Path:
    bad = tmp_path / "deploy.json"
    bad.write_text('{"lan": {"ip": "192.168.1.256"}}')
    return bad


def test_pad_rejects_an_overlong_replacement() -> None:
    with pytest.raises(BuildError, match="Growing a UFS file"):
        builder.pad(b"x" * 10, 5, "test payload")


def test_pad_fills_with_comments() -> None:
    assert builder.pad(b"abc", 6, "x") == b"abc###"


def test_esp_payload_names_are_8_3() -> None:
    names = [name for name, _ in builder.esp_files(SAMPLE)]
    assert names == ["INSTALL.SH", "APPLY.PY", "DEPLOY.JSN"]


def test_missing_base_is_reported(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="missing"):
        builder.build(tmp_path / "nope.img", tmp_path / "out.img", SAMPLE)


def test_bad_profile_is_reported(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="settings not accepted"):
        builder.build(_dummy_base(tmp_path), tmp_path / "out.img",
                      _bad_profile(tmp_path))


def test_a_plain_file_is_not_an_opnsense_image(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="not an OPNsense disk image"):
        builder.build(_dummy_base(tmp_path), tmp_path / "out.img", SAMPLE)


def test_refuses_to_overwrite_the_base(tmp_path: Path) -> None:
    base = _dummy_base(tmp_path)
    with pytest.raises(BuildError, match="overwrite the original"):
        builder.build(base, base, SAMPLE)


def test_checking_a_file_does_not_trip_the_overwrite_guard(tmp_path: Path) -> None:
    base = _dummy_base(tmp_path)
    with pytest.raises(BuildError) as info:
        builder.build(base, base, SAMPLE, verify_only=True)
    assert "overwrite" not in str(info.value)


def test_refuses_to_replace_an_existing_output(tmp_path: Path) -> None:
    out = tmp_path / "installer.img"
    out.write_bytes(b"old build")
    with pytest.raises(BuildError, match="already here"):
        builder.build(_dummy_base(tmp_path), out, SAMPLE)


def test_refuses_to_build_from_an_installer(tmp_path: Path, monkeypatch) -> None:
    class FakeEntry:
        offset = 0
        size = 64
        is_file = True

    class FakeFS:
        bsize = 4096

        def lookup(self, path):
            return FakeEntry()

        def read(self, entry):
            return b"#!/bin/sh\n# kindling-loader: already patched\n"

        def close(self):
            pass

    monkeypatch.setattr(builder, "_open_fs",
                        lambda image: (FakeFS(), FakeEntry(),
                                       b"#!/bin/sh\n# kindling-loader\n",
                                       None, None))
    base = _dummy_base(tmp_path)
    with pytest.raises(BuildError, match="already a kindling installer"):
        builder.build(base, tmp_path / "out.img", SAMPLE)


def test_read_version_notices_a_finished_installer(monkeypatch) -> None:
    """A built installer still reports the stock version, so say so separately."""

    class FakeEntry:
        is_file = True

        def __init__(self, path):
            self.path = path

    class FakeFS:
        def lookup(self, path):
            return FakeEntry(path)

        def read(self, entry):
            if entry.path == builder.VERSION_PATH:
                return b'{"CORE_ABI": "26.7", "CORE_ARCH": "amd64"}'
            return b"#!/bin/sh\n# kindling-loader\n"

    monkeypatch.setattr(builder.ufs2, "open_image",
                        lambda image: _FakeContext(FakeFS()))
    info = builder.read_version("whatever.img")
    assert info.version == "26.7"
    assert info.installer is True


class _FakeContext:
    def __init__(self, fs):
        self._fs = fs

    def __enter__(self):
        return self._fs

    def __exit__(self, *exc):
        return False


def test_dry_run_reports_without_writing(tmp_path: Path, monkeypatch) -> None:
    class FakeEntry:
        offset = 0
        size = 4096
        is_file = True

    class FakeFS:
        bsize = 4096

        def lookup(self, path):
            return FakeEntry()

        def read(self, entry):
            return b"#!/bin/sh\necho stock\n"

        def close(self):
            pass

    class FakePart:
        index = 1
        start = 4096

    monkeypatch.setattr(builder, "_open_fs",
                        lambda image: (FakeFS(), FakeEntry(),
                                       b"#!/bin/sh\necho stock\n", None, None))
    monkeypatch.setattr(builder.ufs2, "esp_partition", lambda image: FakePart())
    base = _dummy_base(tmp_path)
    result = builder.build(base, tmp_path / "out.img", SAMPLE, dry_run=True)
    assert not (tmp_path / "out.img").exists()
    assert result.esp_offset == 4096


# -- version sniffing -----------------------------------------------------
def test_version_of_a_plain_file_is_unknown(tmp_path: Path) -> None:
    base = _dummy_base(tmp_path)
    info = builder.read_version(base)
    assert not info.usable
    assert "not an OPNsense disk image" in (info.error or "")


def test_version_is_read_from_the_image(monkeypatch, tmp_path: Path) -> None:
    payload = b'{"CORE_ABI": "26.7", "CORE_ARCH": "amd64"}'

    class FakeEntry:
        is_file = True

    class FakeFS:
        def lookup(self, path):
            return FakeEntry()

        def read(self, entry):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(builder.ufs2, "open_image", lambda path: FakeFS())
    info = builder.read_version(_dummy_base(tmp_path))
    assert info.usable and info.version == "26.7" and info.arch == "amd64"


def test_version_file_without_abi_is_reported(monkeypatch, tmp_path: Path) -> None:
    class FakeEntry:
        is_file = True

    class FakeFS:
        def lookup(self, path):
            return FakeEntry()

        def read(self, entry):
            return b'{"CORE_ARCH": "amd64"}'

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(builder.ufs2, "open_image", lambda path: FakeFS())
    info = builder.read_version(_dummy_base(tmp_path))
    assert not info.usable and "CORE_ABI" in (info.error or "")
