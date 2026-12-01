"""One background thread for the slow jobs, and a queue the window drains."""
from __future__ import annotations

import queue
import threading
import traceback
from typing import Any, Callable

from kindling_core.errors import Cancelled

from . import events


class TaskContext:
    """Handed to a task: log, progress, cancel.  Safe to call from any thread."""

    def __init__(self, bus: queue.Queue, cancel: threading.Event) -> None:
        self._bus = bus
        self._cancel = cancel

    def note(self, level: str, text: str) -> None:
        self._bus.put(events.Log(level, text))

    def ok(self, text: str) -> None:
        self.note(events.OK, text)

    def info(self, text: str) -> None:
        self.note(events.INFO, text)

    def warn(self, text: str) -> None:
        self.note(events.WARN, text)

    def progress(self, done: int, total: int, note: str = "") -> None:
        self._bus.put(events.Progress(done, total, note))

    def cancelled(self) -> bool:
        return self._cancel.is_set()


class Worker:
    """A single background thread: two slow jobs at once would only confuse."""

    def __init__(self) -> None:
        self.bus: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def submit(self, job: Callable[[TaskContext], Any]) -> bool:
        if self.busy:
            return False
        self._cancel.clear()
        context = TaskContext(self.bus, self._cancel)

        def run() -> None:
            try:
                result = job(context)
            except Cancelled:
                self.bus.put(events.Stopped())
            except Exception as exc:  # noqa: BLE001 - shown to the user, not swallowed
                self.bus.put(events.Failed(str(exc), traceback.format_exc()))
            else:
                self.bus.put(events.Done(result))
            finally:
                self._thread = None

        self._thread = threading.Thread(target=run, name="kindling-worker",
                                        daemon=True)
        self._thread.start()
        return True

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
