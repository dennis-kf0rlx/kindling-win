"""Messages a background task sends back to the window."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

OK, INFO, WARN, FAIL, DETAIL = "ok", "info", "warn", "fail", "detail"


@dataclass(frozen=True)
class Log:
    level: str
    text: str


@dataclass(frozen=True)
class Progress:
    done: int
    total: int
    note: str = ""

    @property
    def fraction(self) -> float:
        if self.total <= 0:
            return 0.0
        return max(0.0, min(1.0, self.done / self.total))


@dataclass(frozen=True)
class Done:
    result: Any = None


@dataclass(frozen=True)
class Failed:
    message: str
    detail: str = ""


@dataclass(frozen=True)
class Stopped:
    """The user cancelled; not an error."""

    message: str = "Stopped."


@dataclass
class Task:
    """What a page passes into the worker: callbacks and a cancel flag."""

    emit: Any = field(default=None)
    cancelled: Any = field(default=None)
