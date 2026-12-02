"""Only one Kindling window at a time."""
from __future__ import annotations

import socket
import time

from app.single import Single


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_the_first_launch_gets_it_and_the_second_does_not() -> None:
    port = free_port()
    first = Single(port=port)
    second = Single(port=port)
    try:
        assert first.acquire() is True
        assert second.acquire() is False
    finally:
        first.release()
        second.release()


def test_the_second_launch_asks_the_first_to_come_forward() -> None:
    port = free_port()
    first = Single(port=port)
    second = Single(port=port)
    try:
        assert first.acquire() is True
        assert second.acquire() is False
        assert second.notify_existing() is True
        deadline = time.monotonic() + 3
        while not first.take_request() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert first.take_request() is False  # the request is a one-shot
    finally:
        first.release()
        second.release()


def test_releasing_lets_the_next_launch_in() -> None:
    port = free_port()
    first = Single(port=port)
    assert first.acquire() is True
    first.release()
    again = Single(port=port)
    try:
        assert again.acquire() is True
    finally:
        again.release()
