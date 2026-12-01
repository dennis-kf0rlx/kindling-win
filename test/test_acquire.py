"""Download, checksum and unpacking, against a local HTTP server."""
from __future__ import annotations

import bz2
import hashlib
import http.server
import threading
from pathlib import Path

import pytest

from kindling_core import acquire
from kindling_core.errors import AcquireError, Cancelled


class Handler(http.server.BaseHTTPRequestHandler):
    payload = b""
    ranges_supported = True

    def do_GET(self) -> None:  # noqa: N802 - http.server's spelling
        start = 0
        header = self.headers.get("Range")
        if header and self.ranges_supported:
            start = int(header.split("=")[1].split("-")[0])
        body = self.payload[start:]
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body)))
        if start:
            self.send_header("Content-Range",
                             f"bytes {start}-{len(self.payload) - 1}/{len(self.payload)}")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


@pytest.fixture()
def server():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_parse_checksums_both_styles() -> None:
    text = (
        "SHA256 (OPNsense-26.7-vga-amd64.img.bz2) = " + "a" * 64 + "\n"
        + "b" * 64 + "  OPNsense-26.7-dvd-amd64.iso.bz2\n"
        "# comment\n"
        "garbage line\n"
    )
    parsed = acquire.parse_checksums(text)
    assert parsed["OPNsense-26.7-vga-amd64.img.bz2"] == "a" * 64
    assert parsed["OPNsense-26.7-dvd-amd64.iso.bz2"] == "b" * 64
    assert len(parsed) == 2


def test_download_verifies_and_renames(server, tmp_path: Path) -> None:
    Handler.payload = b"hello kindling" * 1000
    url = f"http://127.0.0.1:{server.server_port}/image.bin"
    expected = hashlib.sha256(Handler.payload).hexdigest()
    dest = tmp_path / "image.bin"

    result = acquire.download([url], dest, expected=expected)

    assert result == dest
    assert dest.read_bytes() == Handler.payload
    assert not (tmp_path / "image.bin.part").exists()


def test_download_resumes_from_a_part_file(server, tmp_path: Path) -> None:
    Handler.payload = b"0123456789" * 5000
    url = f"http://127.0.0.1:{server.server_port}/image.bin"
    expected = hashlib.sha256(Handler.payload).hexdigest()
    dest = tmp_path / "image.bin"
    (tmp_path / "image.bin.part").write_bytes(Handler.payload[:7000])

    acquire.download([url], dest, expected=expected)
    assert dest.read_bytes() == Handler.payload


def test_download_refuses_a_bad_checksum(server, tmp_path: Path) -> None:
    Handler.payload = b"not what you ordered"
    url = f"http://127.0.0.1:{server.server_port}/image.bin"
    dest = tmp_path / "image.bin"

    with pytest.raises(AcquireError, match="checksum"):
        acquire.download([url], dest, expected="0" * 64)
    assert not dest.exists()
    assert not (tmp_path / "image.bin.part").exists()


def test_download_can_be_cancelled(server, tmp_path: Path) -> None:
    Handler.payload = b"x" * 200_000
    url = f"http://127.0.0.1:{server.server_port}/image.bin"
    def cancel() -> bool:
        return True

    with pytest.raises(Cancelled):
        acquire.download([url], tmp_path / "image.bin", cancel=cancel)


def test_decompresses_a_bz2_image(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(acquire, "MIN_PLAUSIBLE_IMAGE", 1)
    body = b"disk image contents\n" * 1000
    packed = tmp_path / "image.img.bz2"
    packed.write_bytes(bz2.compress(body))
    dest = tmp_path / "image.img"

    acquire.decompress_bz2(packed, dest)

    assert dest.read_bytes() == body


def test_decompress_rejects_a_truncated_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(acquire, "MIN_PLAUSIBLE_IMAGE", 1)
    packed = tmp_path / "image.img.bz2"
    packed.write_bytes(bz2.compress(b"y" * 10_000)[:40])

    with pytest.raises(AcquireError, match="complete|incomplete|unpack"):
        acquire.decompress_bz2(packed, tmp_path / "image.img")


def test_decompress_rejects_an_empty_result(tmp_path: Path) -> None:
    packed = tmp_path / "image.img.bz2"
    packed.write_bytes(bz2.compress(b""))
    with pytest.raises(AcquireError, match="incomplete"):
        acquire.decompress_bz2(packed, tmp_path / "image.img")


def test_ensure_image_reuses_a_local_image(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(acquire, "MIN_PLAUSIBLE_IMAGE", 1)
    image = tmp_path / "OPNsense-26.7-vga-amd64.img"
    image.write_bytes(b"already here")

    assert acquire.ensure_image(tmp_path) == image


def test_cache_root_follows_the_environment(tmp_path: Path) -> None:
    assert str(acquire.cache_root()).startswith(str(tmp_path))
    assert acquire.cache_root() != acquire.download_dir()
    assert acquire.download_dir().name.lower() == "downloads"


# -- certificate trouble --------------------------------------------------
def _cert_error():
    import ssl
    import urllib.error

    return urllib.error.URLError(
        ssl.SSLCertVerificationError("unable to get local issuer certificate"))


def test_certificate_problems_are_recognised() -> None:
    assert acquire._is_certificate_problem(_cert_error())
    assert not acquire._is_certificate_problem(
        __import__("urllib.error", fromlist=["URLError"]).URLError("timed out"))


def test_download_falls_back_to_curl(monkeypatch, tmp_path: Path) -> None:
    payload = b"fetched by curl"
    dest = tmp_path / "image.bin"

    def refuse(*args, **kwargs):
        raise _cert_error()

    def fake_curl(url, path, timeout):
        path.write_bytes(payload)
        return True

    monkeypatch.setattr(acquire, "_open", refuse)
    monkeypatch.setattr(acquire, "_windows_store_context", lambda: None)
    monkeypatch.setattr(acquire, "_run_curl_download", fake_curl)

    assert acquire.download(["https://example.invalid/x"], dest) == dest
    assert dest.read_bytes() == payload


def test_download_retries_with_the_windows_store(monkeypatch, tmp_path: Path) -> None:
    payload = b"trusted by the store"
    dest = tmp_path / "image.bin"
    monkeypatch.setattr(acquire, "_windows_store_context", lambda: "STORE")

    class Reply:
        status = 200
        headers: dict = {}

        def read(self, _n=-1):
            nonlocal sent
            if sent:
                return b""
            sent = True
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    sent = False

    def opener(url, *, timeout, headers=None, context=None):
        if context is None:
            raise _cert_error()
        return Reply()

    monkeypatch.setattr(acquire, "_open", opener)
    monkeypatch.setattr(acquire, "_run_curl_download",
                        lambda *a: (_ for _ in ()).throw(AssertionError("curl used")))

    acquire.download(["https://example.invalid/x"], dest)
    assert dest.read_bytes() == payload


def test_checksum_list_falls_back_to_curl(monkeypatch) -> None:
    text = "SHA256 (OPNsense-26.7-vga-amd64.img.bz2) = " + "a" * 64 + "\n"

    def refuse(*args, **kwargs):
        raise _cert_error()

    monkeypatch.setattr(acquire, "_open", refuse)
    monkeypatch.setattr(acquire, "_windows_store_context", lambda: None)
    monkeypatch.setattr(acquire, "_run_curl_text", lambda url, timeout: text)

    found = acquire.fetch_checksums("26.7")
    assert found["OPNsense-26.7-vga-amd64.img.bz2"] == "a" * 64


def test_downloads_folder_comes_from_the_shell(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(acquire, "_shell_folder", lambda name: tmp_path)
    assert acquire.download_dir() == tmp_path


def test_downloads_folder_falls_back_to_the_profile(monkeypatch) -> None:
    monkeypatch.setattr(acquire, "_shell_folder", lambda name: None)
    assert acquire.download_dir() == Path.home() / "Downloads"


def test_state_folder_comes_from_the_shell(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("KINDLING_CACHE", raising=False)
    monkeypatch.setattr(acquire.sys, "platform", "win32")
    monkeypatch.setattr(
        acquire, "_shell_folder",
        lambda name: tmp_path if name == "Local AppData" else None)
    assert acquire.cache_root() == tmp_path / "kindling"
