"""The running commentary pane: what the app is doing, and where it went."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

from .. import events

COLOURS = {
    events.OK: "#1a7f37",
    events.INFO: "#24292f",
    events.WARN: "#9a6700",
    events.FAIL: "#cf222e",
    events.DETAIL: "#6e7781",
}


class LogPane(ttk.Frame):
    """A read-only log with Copy and Save. The user can always see the reason."""

    def __init__(self, master, rows: int = 12) -> None:
        super().__init__(master)
        self.show_details = False
        self.text = tk.Text(self, height=rows, wrap="word", state="disabled",
                            relief="flat", borderwidth=0, padx=10, pady=6,
                            background="#ffffff", foreground="#16202b",
                            highlightthickness=1,
                            highlightbackground="#d6e2f0",
                            highlightcolor="#1f6feb",
                            insertbackground="#16202b")
        scrollbar = ttk.Scrollbar(self, orient="vertical",
                                  command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        for level, colour in COLOURS.items():
            self.text.tag_configure(level, foreground=colour)
        self.text.tag_configure("time", foreground="#6e7781")

        buttons = ttk.Frame(self)
        self.details_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(buttons, text="Details", variable=self.details_var,
                        command=self.toggle_details).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Copy", width=8,
                   command=self.copy).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="Save…", width=8,
                   command=self.save).pack(side="left")

        self.text.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        buttons.grid(row=1, column=0, columnspan=2, sticky="e", pady=(4, 0))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

    # -- contents ---------------------------------------------------------
    def toggle_details(self) -> None:
        self.show_details = bool(self.details_var.get())

    def append(self, level: str, message: str) -> None:
        if level == events.DETAIL and not self.show_details:
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        self.text.configure(state="normal")
        self.text.insert("end", f"{stamp}  ", "time")
        self.text.insert("end", message.rstrip() + "\n",
                         level if level in COLOURS else events.INFO)
        self.text.see("end")
        self.text.configure(state="disabled")

    def clear(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")

    def contents(self) -> str:
        return self.text.get("1.0", "end")

    # -- buttons ----------------------------------------------------------
    def copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.contents())

    def save(self) -> None:
        from kindling_core import acquire

        path = filedialog.asksaveasfilename(
            title="Save the log",
            initialdir=str(acquire.download_dir()),
            defaultextension=".log",
            filetypes=[("Log file", "*.log"), ("Text file", "*.txt")])
        if not path:
            return
        try:
            Path(path).write_text(self.contents(), encoding="utf-8")
            self.append(events.OK, f"log saved to {path}")
        except OSError as exc:
            self.append(events.FAIL, f"could not save the log: {exc}")
