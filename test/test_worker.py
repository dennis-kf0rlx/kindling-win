"""The single background thread and the messages it sends back."""
from __future__ import annotations

import queue
import time

from app import events
from app.worker import Worker
from kindling_core.errors import Cancelled


def _drain(worker: Worker, timeout: float = 5.0) -> list:
    messages = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            message = worker.bus.get(timeout=0.05)
        except queue.Empty:
            continue
        messages.append(message)
        if isinstance(message, (events.Done, events.Failed, events.Stopped)):
            worker.wait(2.0)
            return messages
    raise AssertionError("the worker said nothing")


def test_a_task_reports_and_finishes() -> None:
    worker = Worker()

    def job(ctx):
        ctx.info("starting")
        ctx.progress(5, 10, "half")
        return 42

    assert worker.submit(job)
    messages = _drain(worker)
    assert isinstance(messages[0], events.Log)
    assert isinstance(messages[1], events.Progress)
    assert isinstance(messages[-1], events.Done)
    assert messages[-1].result == 42


def test_an_exception_becomes_a_readable_failure() -> None:
    worker = Worker()

    def job(ctx):
        raise RuntimeError("disk on fire")

    worker.submit(job)
    messages = _drain(worker)
    assert isinstance(messages[-1], events.Failed)
    assert "disk on fire" in messages[-1].message
    assert messages[-1].detail


def test_cancel_becomes_a_stop_not_an_error() -> None:
    worker = Worker()

    def job(ctx):
        for _ in range(200):
            if ctx.cancelled():
                raise Cancelled()
            time.sleep(0.01)
        return "not cancelled"

    worker.submit(job)
    time.sleep(0.05)
    worker.cancel()
    messages = _drain(worker)
    assert isinstance(messages[-1], events.Stopped)


def test_one_job_at_a_time() -> None:
    worker = Worker()

    def slow(ctx):
        time.sleep(0.2)
        return 1

    assert worker.submit(slow)
    assert not worker.submit(slow)
    _drain(worker)
