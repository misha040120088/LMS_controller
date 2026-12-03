"""Дашборд: информация, метрики, игроки онлайн, быстрые действия."""
from __future__ import annotations

import os
import socket
import threading
import time
import tkinter as tk

from ..utils import Utils
from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, Tooltip

try:
    import psutil
except ImportError:
    psutil = None


class DashboardMixin:
    # ---- сборка ----

    def _build_dashboard(self, f):
        t = self.theme
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        f.rowconfigure(1, weight=1)

        row0 = self._frame(f)
        row0.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, SPACE_SM))
        row0.columnconfigure(0, weight=1)
        row0.columnconfigure(1, weight=1)

        info_card = self._make_card(row0, "Информация о сервере")
        info_card.grid(row=0, column=0, sticky="nsew", padx=(0, SPACE_XS))
        self.info_text = self._make_text(info_card, height=10)
        self.info_text.pack(fill="both", expand=True, padx=SPACE_MD,
                             pady=(SPACE_XS, SPACE_MD))

        metrics_card = self._make_card(row0, "Мониторинг")
        metrics_card.grid(row=0, column=1, sticky="nsew", padx=(SPACE_XS, 0))
        self.metrics_text = self._make_text(metrics_card, height=6)
        self.metrics_text.pack(fill="both", expand=True, padx=SPACE_MD,
                                pady=(SPACE_XS, 0))
        self.cpu_canvas = tk.Canvas(metrics_card, height=60, bg=t["panel"],
                                     highlightthickness=0, bd=0)
        self.cpu_canvas.pack(fill="x", padx=SPACE_MD, pady=(0, SPACE_MD))

        players_card = self._make_card(f, "Игроки онлайн")
        players_card.grid(row=1, column=0, columnspan=2, sticky="nsew",
                          pady=(SPACE_SM, SPACE_SM))
        self.players_online_text = self._make_text(players_card, height=4)
        self.players_online_text.pack(fill="both", expand=True, padx=SPACE_MD,
                                       pady=(SPACE_XS, SPACE_MD))

        actions_card = self._make_card(f, "Быстрые действия")
        actions_card.grid(row=2, column=0, columnspan=2, sticky="ew")
        btn_row = self._frame(actions_card, fg_color=t["panel"])
        btn_row.pack(fill="x", padx=SPACE_MD, pady=(SPACE_XS, SPACE_MD))
        buttons = [
            ("▶ Запустить", self.start_server, t["success"]),
            ("⏹ Остановить", self.stop_server, t["danger"]),
            ("💾 Бэкап", self.create_backup, None),
            ("🔄 Обновить", self.refresh_all, None),
            ("🧩 Моды", lambda: self._switch_tab("mods"), None),
            ("🖥 Консоль", lambda: self._switch_tab("console"), None),
            ("👥 Игроки", lambda: self._switch_tab("players"), None),
        ]
        for text, cmd, color in buttons:
            self._button(btn_row, text=text, command=cmd,
                         fg_color=color if color else t["panel_alt"],
                         hover_color=color if color else t["border"],
                         font=self._font_bold
                         ).pack(side="left", expand=True, fill="x",
                                padx=SPACE_XS)

    # ---- обновление ----

    def _monitor_tick(self):
        if self._rebuilding:
            self._monitor_job = self.root.after(2000, self._monitor_tick)
            return
        try:
            self._update_metrics()
            self._update_info()
            self._update_players_online()
            self._draw_cpu_graph()
            self._update_tab_badges()
        finally:
            self._monitor_job = self.root.after(2000, self._monitor_tick)

    def _update_tab_badges(self):
        if self._rebuilding:
            return
        try:
            console_btn = self._tab_buttons.get("console")
            if console_btn:
                base = "Консоль"
                if self._console_new_lines > 0 and self._current_tab != "console":
                    console_btn.configure(text=f"{base}  ● {self._console_new_lines}")
                else:
                    console_btn.configure(text=base)
            players_btn = self._tab_buttons.get("players")
            if players_btn:
                base = "Игроки"
                if self._players_online_count > 0:
                    players_btn.configure(text=f"{base}  ({self._players_online_count})")
                else:
                    players_btn.configure(text=base)
        except Exception:
            pass

    def _update_info(self):
        text_w = getattr(self, "info_text", None)
        if text_w is None:
            return
        text_w.configure(state="normal")
        text_w.delete("1.0", tk.END)
        name = self.current_server_name or "—"
        path = self.current_server_path or "—"
        exists = "да" if self.current_server_path and \
                         os.path.isdir(self.current_server_path) else "нет"
        lines = [f"Имя:        {name}", f"Путь:       {path}",
                 f"Существует: {exists}"]
        if self.current_server_path and os.path.isdir(self.current_server_path):
            props = os.path.join(self.current_server_path, "server.properties")
            if os.path.exists(props):
                lines.append(f"properties: {Utils.format_size(os.path.getsize(props))}")
            world = os.path.join(self.current_server_path, self._level_name())
            if os.path.isdir(world):
                total = 0
                for r, _, fs in os.walk(world):
                    for fn in fs:
                        fp = os.path.join(r, fn)
                        try:
                            total += os.path.getsize(fp)
                        except OSError:
                            pass
                lines.append(f"Размер world: {Utils.format_size(total)}")
            port = self._get_server_port()
            if port:
                now = time.time()
                if now - self._last_port_check > 10:
                    self._last_port_check = now
                    threading.Thread(target=self._port_check_worker,
                                     args=(port,), daemon=True).start()
                state = "открыт" if self._port_open else "закрыт"
                lines.append(f"Порт: {port} ({state})")
        text_w.insert("1.0", "\n".join(lines))
        text_w.configure(state="disabled")

    def _port_check_worker(self, port: int):
        result = self._check_port(port)
        self.root.after(0, self._set_port_open, result)

    def _set_port_open(self, value: bool):
        self._port_open = value

    def _update_metrics(self):
        text_w = getattr(self, "metrics_text", None)
        if text_w is None:
            return
        text_w.configure(state="normal")
        text_w.delete("1.0", tk.END)
        name = self.current_server_name
        proc = self.server_manager.get_process(name) if name else None
        running = proc is not None and proc.poll() is None
        self._update_status_pill(running)
        if not running:
            text_w.insert("1.0", "Сервер не запущен.\n")
            text_w.configure(state="disabled")
            self._cpu_history.append(0)
            self._ram_history.append(0)
            if len(self._cpu_history) > 60:
                self._cpu_history.pop(0)
                self._ram_history.pop(0)
            return
        lines = [f"PID: {proc.pid}"]
        cpu = 0
        ram = 0
        if psutil is not None:
            try:
                p = psutil.Process(proc.pid)
                with p.oneshot():
                    cpu = p.cpu_percent(interval=None)
                    ram = p.memory_info().rss / (1024 * 1024)
                    nthreads = p.num_threads()
                lines.append(f"CPU: {cpu:.1f}%")
                lines.append(f"RAM: {ram:.1f} MB")
                start = self.server_manager.get_start_time(name)
                if start:
                    lines.append(f"Uptime: {Utils.format_uptime(time.time() - start)}")
                lines.append(f"Потоков: {nthreads}")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        self._cpu_history.append(cpu)
        self._ram_history.append(ram)
        if len(self._cpu_history) > 60:
            self._cpu_history.pop(0)
            self._ram_history.pop(0)
        text_w.insert("1.0", "\n".join(lines))
        text_w.configure(state="disabled")

    def _update_status_pill(self, running: bool):
        t = self.theme
        try:
            color = t["success"] if running else t["warning"]
            self.status_dot.itemconfigure(self._dot_id, fill=color)
            if running:
                self.status_label.configure(text="running", fg=t["success"])
                start = self.server_manager.get_start_time(self.current_server_name)
                uptime = Utils.format_uptime(time.time() - start) if start else "—"
                self.status_meta.configure(
                    text=f"{self.current_server_name or '—'}  ·  {uptime}  ·  "
                         f"{self._players_online_count} online")
            else:
                self.status_label.configure(text="stopped", fg=t["warning"])
                self.status_meta.configure(text=self.current_server_name or "—")
        except tk.TclError:
            pass

    def _draw_cpu_graph(self):
        c = getattr(self, "cpu_canvas", None)
        if c is None:
            return
        c.delete("all")
        w = c.winfo_width() or 300
        h = c.winfo_height() or 60
        if len(self._cpu_history) < 2:
            return
        max_val = max(max(self._cpu_history), 1)
        pts = []
        n = len(self._cpu_history)
        for i, v in enumerate(self._cpu_history):
            x = (i / max(n - 1, 1)) * w
            y = h - (v / max_val) * (h - 10) - 5
            pts.extend([x, y])
        if len(pts) >= 4:
            c.create_line(*pts, fill=self.theme["accent"], width=2, smooth=True)

    def _update_players_online(self):
        text_w = getattr(self, "players_online_text", None)
        if text_w is None:
            return
        if not self.current_server_name or \
                not self.server_manager.is_running(self.current_server_name):
            self._set_online_text("Сервер не запущен.\n")
            return
        rcon = self._get_rcon()
        if rcon is None or not rcon.available:
            self._set_online_text("RCON не настроен (Настройки → RCON).\n")
            return

        def on_done(resp):
            self._schedule_ui(lambda: self._handle_players_response(resp))

        def on_err(e):
            self._schedule_ui(lambda: self._set_online_text(f"RCON: {e}\n"))

        rcon.command_async("list", on_done, on_err, timeout=1)

    def _handle_players_response(self, resp: str):
        self._set_online_text(resp + "\n")
        try:
            if "There are" in resp:
                part = resp.split("There are", 1)[1]
                self._players_online_count = int(part.strip().split()[0])
        except Exception:
            pass

    def _set_online_text(self, text: str):
        try:
            w = getattr(self, "players_online_text", None)
            if w is None:
                return
            w.configure(state="normal")
            w.delete("1.0", tk.END)
            w.insert("1.0", text)
            w.configure(state="disabled")
        except tk.TclError:
            pass

    def _get_server_port(self):
        if not self.current_server_path:
            return None
        props = os.path.join(self.current_server_path, "server.properties")
        if not os.path.isfile(props):
            return None
        try:
            for line in open(props, encoding="utf-8", errors="replace"):
                if line.strip().startswith("server-port="):
                    return int(line.split("=", 1)[1].strip())
        except Exception:
            pass
        return 25565

    def _check_port(self, port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            return False

    def _level_name(self) -> str:
        if self._level_name_cache is not None and \
                self._level_name_cache_path == self.current_server_path:
            return self._level_name_cache
        level_name = "world"
        props = os.path.join(self.current_server_path or "", "server.properties")
        if os.path.isfile(props):
            try:
                for line in open(props, encoding="utf-8", errors="replace"):
                    if line.strip().startswith("level-name="):
                        level_name = line.split("=", 1)[1].strip()
                        break
            except Exception:
                pass
        self._level_name_cache = level_name
        self._level_name_cache_path = self.current_server_path
        return level_name