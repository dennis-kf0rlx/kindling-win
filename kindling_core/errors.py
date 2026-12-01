"""Shared exceptions."""
from __future__ import annotations


class Cancelled(Exception):
    """The user asked to stop, or the window is closing."""


class KindlingError(Exception):
    """A problem we can explain to the user in one sentence."""


class BuildError(KindlingError):
    """The image could not be built."""


class AcquireError(KindlingError):
    """The image could not be downloaded or unpacked."""
