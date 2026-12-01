"""Small form pieces: a labelled entry with help text, and a radio row."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable


class Field(ttk.Frame):
    """A label, an entry and one line of plain English."""

    def __init__(self, master, label: str, help_text: str = "",
                 value: str = "", width: int = 28,
                 on_change: Callable[[], None] | None = None) -> None:
        super().__init__(master)
        self.variable = tk.StringVar(value=value)
        self.on_change = on_change
        ttk.Label(self, text=label).grid(row=0, column=0, sticky="w")
        self.entry = ttk.Entry(self, textvariable=self.variable, width=width)
        self.entry.grid(row=0, column=1, sticky="w", padx=(8, 0))
        if help_text:
            ttk.Label(self, text=help_text, foreground="#57606a").grid(
                row=1, column=0, columnspan=2, sticky="w", pady=(1, 6))
        else:
            self.columnconfigure(1, weight=1)
        self.variable.trace_add("write", lambda *_: self._changed())

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def get(self) -> str:
        return self.variable.get().strip()

    def set(self, value: str) -> None:
        self.variable.set(value)

    def enable(self, state: bool) -> None:
        self.entry.configure(state="normal" if state else "disabled")


class RadioRow(ttk.Frame):
    """A row of radio buttons over one string variable."""

    def __init__(self, master, label: str, options: list[tuple[str, str]],
                 value: str, on_change: Callable[[], None] | None = None) -> None:
        super().__init__(master)
        self.variable = tk.StringVar(value=value)
        self.on_change = on_change
        ttk.Label(self, text=label).grid(row=0, column=0, sticky="w")
        inner = ttk.Frame(self)
        inner.grid(row=0, column=1, sticky="w", padx=(8, 0))
        for index, (text, option) in enumerate(options):
            ttk.Radiobutton(inner, text=text, value=option,
                            variable=self.variable,
                            command=self._changed).grid(row=0, column=index,
                                                        padx=(0, 12), sticky="w")
        self.variable.trace_add("write", lambda *_: self._changed())

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def get(self) -> str:
        return self.variable.get()

    def set(self, value: str) -> None:
        self.variable.set(value)


class CheckRow(ttk.Frame):
    def __init__(self, master, label: str, value: bool = False,
                 on_change: Callable[[], None] | None = None) -> None:
        super().__init__(master)
        self.variable = tk.BooleanVar(value=value)
        self.on_change = on_change
        ttk.Checkbutton(self, text=label, variable=self.variable,
                        command=self._changed).grid(row=0, column=0, sticky="w")

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def get(self) -> bool:
        return bool(self.variable.get())


def heading(master, text: str) -> ttk.Label:
    return ttk.Label(master, text=text, font=("Segoe UI", 14, "bold"))


def body(master, text: str) -> ttk.Label:
    return ttk.Label(master, text=text, wraplength=640, justify="left",
                     foreground="#24292f")
