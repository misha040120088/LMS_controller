"""Общие виджеты: Tooltip, Toast, константы отступов."""
from __future__ import annotations

import tkinter as tk

SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 12
SPACE_LG = 16
PAD = 8


class Tooltip:
    def __init__(self, widget, text: str, delay: int = 400):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._after = None
        self._tip = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def _schedule(self, _e=None):
        self._hide()
        self._after = self.widget.after(self.delay, self._show)

    def _show(self):
        try:
            x = self.widget.winfo_rootx() + 20
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        except tk.TclError:
            return
        self._tip = tk.Toplevel(self.widget)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self._tip, text=self.text, justify="left",
                 bg="#21262d", fg="#e6edf3", padx=8, pady=4,
                 relief="solid", borderwidth=1,
                 font=("Segoe UI", 9)).pack()

    def _hide(self, _e=None):
        if self._after:
            try:
                self.widget.after_cancel(self._after)
            except Exception:
                pass
            self._after = None
        if self._tip:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class Toast:
    _active: list = []

    def __init__(self, root, text: str, kind: str = "info", duration: int = 2500):
        colors = {"info": "#2f81f7", "success": "#3fb950",
                  "warning": "#d29922", "error": "#f85149"}
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        try:
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass
        frame = tk.Frame(self.win, bg=colors.get(kind, colors["info"]),
                         padx=16, pady=10)
        frame.pack()
        tk.Label(frame, text=text, bg=colors.get(kind, colors["info"]),
                 fg="white", font=("Segoe UI", 10)).pack()
        self.win.update_idletasks()
        w, h = self.win.winfo_width(), self.win.winfo_height()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        offset = sum(t.win.winfo_height() + 8 for t in Toast._active
                     if t.win.winfo_exists())
        self.win.geometry(f"+{sw - w - 20}+{sh - h - 60 - offset}")
        Toast._active.append(self)
        self.win.after(duration, self._destroy)

    def _destroy(self):
        try:
            self.win.destroy()
        except Exception:
            pass
        if self in Toast._active:
            Toast._active.remove(self)