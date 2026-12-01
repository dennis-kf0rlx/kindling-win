"""The address-to-range arithmetic, without opening a window."""
from __future__ import annotations

from app.pages.settings import suggested_range


def test_usual_home_network() -> None:
    assert suggested_range("192.168.77.1", "24") == ("192.168.77.100",
                                                     "192.168.77.199")


def test_keeps_the_address_own_network_part() -> None:
    # /16: the range stays in 10.88.55.0/24, next to the address, not 10.88.0.x
    assert suggested_range("10.88.55.1", "16") == ("10.88.55.100",
                                                   "10.88.55.199")


def test_every_keystroke_of_a_typed_address_parses() -> None:
    assert suggested_range("1", "24") is None          # not an address yet
    assert suggested_range("10.8", "24") is None
    assert suggested_range("10.88.5", "24") is None
    assert suggested_range("10.88.55.1", "24") is not None


def test_subnets_without_room() -> None:
    assert suggested_range("10.88.55.1", "31") is None
    assert suggested_range("10.88.55.1", "32") is None


def test_garbage() -> None:
    assert suggested_range("", "24") is None
    assert suggested_range("junk", "24") is None
    assert suggested_range("10.88.55.1", "99") is None
