"""Вкладка «Консоль»."""
from __future__ import annotations

import tkinter as tk
import tkinter.ttk as ttk
from tkinter import filedialog

from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, PAD, Toast


class ConsoleMixin:
    def _build_console_tab(self, f):
        t = self.theme
        f.rowconfigure(1, weight=1)
        f.columnconfigure(0, weight=1)

        toolbar = self._frame(f)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, SPACE_SM))
        self.console_autoscroll = tk.BooleanVar(value=True)
        self._checkbox(toolbar, text="Автопрокрутка",
                       variable=self.console_autoscroll,
                       font=self._font).pack(side="left", padx=SPACE_XS)
        self._button(toolbar, text="🧹 Очистить", command=self._clear_console,
                     font=self._font).pack(side="left", padx=SPACE_XS)
        self._button(toolbar, text="💾 Сохранить лог", command=self._save_console,
                     font=self._font).pack(side="left", padx=SPACE_XS)

        self._label(toolbar, text="Фильтр:", text_color=t["fg_muted"],
                    font=self._font).pack(side="right",
                                           padx=(SPACE_SM, SPACE_XS))
        self.console_filter_var = tk.StringVar()
        filter_entry = self._entry(toolbar, textvariable=self.console_filter_var,
                                    width=180, placeholder_text="поиск…")
        filter_entry.pack(side="right")
        filter_entry.bind("<KeyRelease>", lambda e: self._apply_console_filter())

        self.console_status = self._label(toolbar, text="ожидание запуска",
                                           text_color=t["fg_muted"], font=self._font)
        self.console_status.pack(side="right", padx=SPACE_SM)

        console_frame = self._frame(f, fg_color=t["panel"], corner_radius=PAD)
        console_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        console_frame.rowconfigure(0, weight=1)
        console_frame.columnconfigure(0, weight=1)

        self.console_text = self._make_text(console_frame, wrap="none")
        self.console_text.grid(row=0, column=0, sticky="nsew",
                                padx=SPACE_XS, pady=SPACE_XS)
        sb = ttk.Scrollbar(console_frame, orient="vertical",
                            command=self.console_text.yview)
        sb.grid(row=0, column=1, sticky="ns", pady=SPACE_XS)
        self.console_text.configure(yscrollcommand=sb.set)

        self.console_text.tag_configure("error", foreground=t["error"])
        self.console_text.tag_configure("warn", foreground=t["warning"])
        self.console_text.tag_configure("info", foreground=t["accent"])
        self.console_text.tag_configure("hidden", elide=True)

        macros = self._frame(f)
        macros.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(SPACE_SM, 0))
        for label, cmd in [
            ("☀ День", "time set day"),
            ("🌙 Ночь", "time set night"),
            ("☁ Ясно", "weather clear"),
            ("🌧 Дождь", "weather rain"),
            ("💾 Сохранить", "save-all"),
        ]:
            self._button(macros, text=label, width=110,
                         command=lambda c=cmd: self._send_macro(c),
                         font=self._font,
                         fg_color=t["panel_alt"], hover_color=t["border"]
                         ).pack(side="left", padx=SPACE_XS)

        input_frame = self._frame(f)
        input_frame.grid(row=3, column=0, columnspan=2, sticky="ew",
                         pady=(SPACE_SM, 0))
        input_frame.columnconfigure(1, weight=1)
        self._label(input_frame, text=">", font=self._font_mono,
                    text_color=t["accent2"], width=20).grid(row=0, column=0)
        self.console_input = self._entry(input_frame, font=self._font_mono,
                                          placeholder_text="команда…")
        self.console_input.grid(row=0, column=1, sticky="ew", padx=SPACE_XS)
        self.console_input.bind("<Return>", self._send_console_command)
        self.console_input.bind("<Up>", self._history_up)
        self.console_input.bind("<Down>", self._history_down)
        self._button(input_frame, text="Отправить",
                     command=self._send_console_command,
                     fg_color=t["accent"], hover_color=t["accent_hover"],
                     font=self._font_bold, width=110
                     ).grid(row=0, column=2, padx=(SPACE_XS, 0))

    def _clear_console(self):
        if not hasattr(self, "console_text"):
            return
        self.console_text.configure(state="normal")
        self.console_text.delete("1.0", tk.END)
        self.console_text.configure(state="disabled")
        self._console_new_lines = 0

    def _save_console(self):
        if not hasattr(self, "console_text"):
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".log",
            filetypes=[("Log", "*.log"), ("Все", "*.*")])
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self.console_text.get("1.0", "end-1c"))
                Toast(self.root, "Лог сохранён.", "success")
            except Exception as e:
                Toast(self.root, f"Не удалось сохранить: {e}", "error")

    def _append_console(self, line: str):
        w = getattr(self, "console_text", None)
        if w is None:
            return
        try:
            w.configure(state="normal")
        except tk.TclError:
            return
        upper = line.upper()
        tag = None
        if any(k in upper for k in ("ERROR", "SEVERE", "FATAL")):
            tag = "error"
        elif "WARN" in upper:
            tag = "warn"
        elif "INFO" in upper:
            tag = "info"
        if tag:
            w.insert(tk.END, line, tag)
        else:
            w.insert(tk.END, line)
        w.configure(state="disabled")
        if self.console_autoscroll.get():
            w.see(tk.END)
        self._console_new_lines += line.count("\n") or 1

    def _apply_console_filter(self):
        if not hasattr(self, "console_text"):
            return
        flt = self.console_filter_var.get().strip().lower()
        self.console_text.configure(state="normal")
        self.console_text.tag_remove("hidden", "1.0", tk.END)
        if flt:
            for i, line in enumerate(
                    self.console_text.get("1.0", "end").splitlines(), 1):
                if flt not in line.lower():
                    self.console_text.tag_add("hidden", f"{i}.0", f"{i}.end")
        self.console_text.configure(state="disabled")

    def _set_console_status(self, text: str):
        if not hasattr(self, "console_status"):
            return
        try:
            self.console_status.configure(text=text)
        except Exception:
            pass

    def refresh_console(self):
        if not hasattr(self, "console_text"):
            return
        self._clear_console()
        if self.current_server_path:
            self._append_console(f"[консоль] сервер: {self.current_server_name}\n")
        running = self.current_server_name and \
                  self.server_manager.is_running(self.current_server_name)
        self._set_console_status("сервер запущен" if running else "ожидание запуска")
        self._console_new_lines = 0
        self._update_tab_badges()

    def _history_up(self, _event):
        if not self.console_history:
            return "break"
        self.console_history_idx = (max(0, self.console_history_idx - 1)
                                    if self.console_history_idx >= 0
                                    else len(self.console_history) - 1)
        self.console_input.delete(0, tk.END)
        self.console_input.insert(0, self.console_history[self.console_history_idx])
        return "break"

    def _history_down(self, _event):
        if not self.console_history:
            return "break"
        self.console_history_idx = min(len(self.console_history) - 1,
                                        self.console_history_idx + 1)
        self.console_input.delete(0, tk.END)
        self.console_input.insert(0, self.console_history[self.console_history_idx])
        return "break"

    def _send_console_command(self, _event=None):
        cmd = self.console_input.get().strip()
        if not cmd:
            return "break"
        self.console_input.delete(0, tk.END)
        self.console_history.append(cmd)
        self.console_history_idx = -1
        self._append_console(f"> {cmd}\n")

        sent = False
        if self.current_server_name:
            sent = self.server_manager.send_command(self.current_server_name, cmd)

        if not sent:
            rcon = self._get_rcon()
            if rcon is not None and rcon.available:
                rcon.command_async(
                    cmd,
                    lambda r: self._schedule_ui(
                        lambda: self._append_console(f"[RCON] {r}\n")),
                    lambda e: self._schedule_ui(
                        lambda: self._append_console(f"[RCON] ошибка: {e}\n")))
                return "break"
            self._append_console("[консоль] сервер не запущен и RCON недоступен\n")
        return "break"

    def _send_macro(self, cmd):
        if cmd is None or not hasattr(self, "console_input"):
            return
        self.console_input.delete(0, tk.END)
        self.console_input.insert(0, cmd)
        self._send_console_command()