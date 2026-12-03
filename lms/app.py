"""Главный класс приложения."""
from __future__ import annotations

import json
import os
import shlex
import tkinter as tk
import tkinter.ttk as ttk
from datetime import datetime, date
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk

from .config import THEMES, load_config, save_config, DATA_DIR
from .events import EventBus
from .rcon import RconClient
from .server_manager import ServerManager
from .utils import detect_launch_command, Utils
from .widgets import SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG, PAD, Tooltip, Toast

from .ui.dashboard import DashboardMixin
from .ui.files import FilesMixin
from .ui.properties import PropertiesMixin
from .ui.mods import ModsMixin
from .ui.console import ConsoleMixin
from .ui.players import PlayersMixin
from .ui.settings import SettingsMixin
from .ui.server_installer import ServerInstallerMixin


class ServerControllerApp(
    ServerInstallerMixin,          # ← первым, чтобы его add_server перекрывал
    DashboardMixin, FilesMixin, PropertiesMixin, ModsMixin,
    ConsoleMixin, PlayersMixin, SettingsMixin,
):
    def __init__(self, root: ctk.CTk):
        self.root = root
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.bus = EventBus()
        self.server_manager = ServerManager(self.bus)

        self.config = load_config()
        self.servers = self.config["servers"]
        self.optional_values = self.config["optional_val"]
        self.rcon_cfg = self.config["rcon"]
        self.app_settings = self.config["app"]

        self.theme_name = self.app_settings.get("theme", "dark")
        self.theme = THEMES.get(self.theme_name, THEMES["dark"])
        self._font_family = self.app_settings.get("font_family", "Segoe UI")
        self._font_size = int(self.app_settings.get("font_size", 12))

        self.current_server_name: str | None = None
        self.current_server_path: str | None = None
        self._files_history: list[str] = []
        self._current_dir: str | None = None
        self._monitor_job = None
        self._rebuilding = False
        self._level_name_cache = None
        self._level_name_cache_path = None
        self._port_open = False
        self._last_port_check = 0
        self._players_online_count = 0
        self._console_new_lines = 0
        self._current_tab = "dashboard"

        self._global_rcon = RconClient(self.rcon_cfg["host"],
                                        self.rcon_cfg["port"],
                                        self.rcon_cfg["password"])
        self._per_rcon = None
        self._per_rcon_key = None

        self._text_widgets: list = []
        self._cards: list = []
        self._tab_buttons: dict = {}
        self._tab_frames: dict = {}
        self._theme_var = None
        self.properties_widgets: dict = {}
        self._properties_loaded_from_file: dict = {}
        self._stats_open_state = None
        self._players_raw: list = []

        self.console_history: list = []
        self.console_history_idx = -1

        self._cpu_history: list = []
        self._ram_history: list = []

        self._subscribe_events()
        self._setup_appearance()
        self._build_ui()
        self._bind_hotkeys()

        if self.servers:
            first = next(iter(self.servers))
            self.server_combo.set(first)
            self.update_server()
        else:
            self.root.title("Lurst's Minecraft Server Controller")
            self.root.after(300, self._first_run_prompt)

        if self.app_settings.get("auto_start") and self.current_server_path:
            self.root.after(1500, self.start_server)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ============ config ============

    def _load_config(self) -> dict:
        return load_config()

    def _save_config(self):
        save_config(self.config)

    def _first_run_prompt(self):
        if not self.servers:
            if messagebox.askyesno("Первый запуск",
                                    "Список серверов пуст.\n\n"
                                    "Добавить сервер сейчас?"):
                self.add_server()

    # ============ server helpers ============

    def _server_path(self, name: str) -> str:
        s = self.servers.get(name)
        if isinstance(s, dict):
            return s.get("path", "")
        if isinstance(s, str):
            return s
        return ""

    def _get_launch_command(self, name: str) -> list | None:
        s = self.servers.get(name)
        if isinstance(s, dict):
            launch = s.get("launch")
            if launch:
                if isinstance(launch, str):
                    try:
                        return shlex.split(launch)
                    except ValueError:
                        return launch.split()
                return launch
        return detect_launch_command(self._server_path(name))

    def _format_launch(self, launch) -> str:
        if not launch:
            return ""
        if isinstance(launch, str):
            return launch
        return " ".join(launch)

    def _parse_launch(self, text: str) -> list | None:
        text = (text or "").strip()
        if not text:
            return None
        try:
            return shlex.split(text)
        except ValueError:
            return text.split()

    def _get_rcon(self) -> RconClient | None:
        if not self.current_server_name:
            return None
        s = self.servers.get(self.current_server_name)
        if isinstance(s, dict):
            rcon = s.get("rcon")
            if rcon and rcon.get("password"):
                key = (rcon.get("host", "127.0.0.1"),
                       int(rcon.get("port", 25575)),
                       rcon.get("password", ""))
                if self._per_rcon_key != key:
                    self._per_rcon_key = key
                    self._per_rcon = RconClient(*key)
                return self._per_rcon
        return self._global_rcon

    # ============ events ============

    def _subscribe_events(self):
        self.bus.on("server_started", self._on_server_started)
        self.bus.on("server_stopped", self._on_server_stopped)
        self.bus.on("server_output", self._on_server_output)
        self.bus.on("server_crashed", self._on_server_crashed)

    def _on_server_started(self, name: str):
        if name != self.current_server_name:
            return
        self._schedule_ui(lambda: self._set_console_status("сервер запущен"))
        self._schedule_ui(lambda: Toast(self.root, "Сервер запущен.", "success"))

    def _on_server_stopped(self, name: str):
        if name != self.current_server_name:
            return
        self._schedule_ui(lambda: self._set_console_status("сервер остановлен"))

    def _on_server_output(self, name: str, line: str):
        if name != self.current_server_name:
            return
        self._schedule_ui(lambda: self._safe_append(line))

    def _on_server_crashed(self, name: str):
        if name != self.current_server_name:
            return
        self._schedule_ui(lambda: self._safe_append(
            "[watchdog] сервер упал, перезапуск через 3с…\n"))
        if self.app_settings.get("watchdog"):
            self.root.after(3000, self.start_server)

    def _schedule_ui(self, fn):
        if self._rebuilding:
            return
        try:
            self.root.after(0, fn)
        except tk.TclError:
            pass

    def _safe_append(self, line: str):
        try:
            if hasattr(self, "console_text") and self.console_text.winfo_exists():
                self._append_console(line)
        except tk.TclError:
            pass

    # ============ appearance ============

    def _setup_appearance(self):
        t = self.theme
        ctk.set_appearance_mode("light" if self.theme_name == "light" else "dark")
        self.root.configure(fg_color=t["bg"])
        self.root.title("Lurst's Minecraft Server Controller")
        try:
            self.root.minsize(1000, 640)
        except Exception:
            pass
        try:
            if os.name == "nt":
                from ctypes import windll
                windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self._font_size = int(self.app_settings.get("font_size", 12))
        self._font = ctk.CTkFont(family=self._font_family, size=self._font_size)
        self._font_bold = ctk.CTkFont(family=self._font_family,
                                       size=self._font_size, weight="bold")
        self._font_mono = ctk.CTkFont(family="Consolas", size=self._font_size)

    def _apply_ttk_styles(self):
        t = self.theme
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        row_h = max(24, int(self._font_size * 2.6))
        style.configure("Files.Treeview",
                        background=t["tree_bg"], fieldbackground=t["tree_bg"],
                        foreground=t["tree_fg"], bordercolor=t["border"],
                        rowheight=row_h, borderwidth=0)
        style.configure("Files.Treeview.Heading",
                        background=t["panel_alt"], foreground=t["accent"],
                        bordercolor=t["border"], borderwidth=0)
        style.map("Files.Treeview",
                  background=[("selected", t["tree_sel_bg"])],
                  foreground=[("selected", t["tree_sel_fg"])])
        style.configure("Vertical.TScrollbar",
                        background=t["panel_alt"], troughcolor=t["bg"],
                        bordercolor=t["border"], arrowcolor=t["fg"],
                        lightcolor=t["panel_alt"], darkcolor=t["panel_alt"])
        style.map("Vertical.TScrollbar",
                  background=[("active", t["border"])])

    def _apply_theme(self, name: str):
        if name not in THEMES or name == self.theme_name:
            return
        self.theme_name = name
        self.theme = THEMES[name]
        self.app_settings["theme"] = name
        self.config["app"] = self.app_settings
        self._save_config()
        self._rebuild_ui()
        Toast(self.root, f"Тема: {name}", "info", 1500)

    def _rebuild_ui(self):
        saved_tab = self._current_tab
        saved_server = self.current_server_name

        def safe_get(var):
            try:
                return getattr(self, var).get()
            except Exception:
                return ""

        saved = {
            "file_filter": safe_get("file_filter_var"),
            "props_filter": safe_get("props_search_var"),
            "console_filter": safe_get("console_filter_var"),
            "players_filter": safe_get("players_filter_var"),
        }

        self._rebuilding = True
        if self._monitor_job:
            try:
                self.root.after_cancel(self._monitor_job)
            except Exception:
                pass
            self._monitor_job = None
        for child in self.root.winfo_children():
            try:
                child.destroy()
            except Exception:
                pass
        self._text_widgets.clear()
        self._cards.clear()
        self._tab_buttons.clear()
        self._tab_frames.clear()
        self.properties_widgets.clear()
        self._properties_loaded_from_file.clear()

        self._setup_appearance()
        self._build_ui()
        self._rebuilding = False

        for key, var_name in [
            ("file_filter", "file_filter_var"),
            ("props_filter", "props_search_var"),
            ("console_filter", "console_filter_var"),
            ("players_filter", "players_filter_var"),
        ]:
            try:
                getattr(self, var_name).set(saved[key])
            except Exception:
                pass

        if saved_server and saved_server in self.servers:
            self.server_combo.set(saved_server)
            self.current_server_name = saved_server
            self.current_server_path = self._server_path(saved_server)
            self.update_server()
        self._switch_tab(saved_tab)

    # ============ UI build ============

    def _build_ui(self):
        t = self.theme
        self._apply_ttk_styles()
        self._cards = []

        # ---- topbar ----
        self.topbar = self._frame(self.root)
        self.topbar.pack(fill="x", padx=SPACE_MD, pady=(SPACE_MD, 0))

        self.btn_menu = self._button(
            self.topbar, text="☰", width=40,
            fg_color=t["panel_alt"], hover_color=t["border"],
            text_color=t["fg"], font=self._font_bold,
            command=self._show_main_menu)
        self.btn_menu.pack(side="left", padx=(0, SPACE_SM))
        Tooltip(self.btn_menu, "Меню")

        self.server_combo = self._combo(
            self.topbar, values=list(self.servers.keys()) or [""],
            width=220, font=self._font_bold,
            command=lambda _v: self.update_server())
        self.server_combo.pack(side="left", padx=(0, SPACE_SM))

        self.btn_add_server = self._button(
            self.topbar, text="➕", width=40,
            fg_color=t["panel_alt"], hover_color=t["border"],
            text_color=t["fg"], font=self._font_bold,
            command=self.add_server)
        self.btn_add_server.pack(side="left", padx=SPACE_XS)
        Tooltip(self.btn_add_server, "Добавить/скачать сервер (Ctrl+N)")

        self.btn_start = self._button(
            self.topbar, text="▶ Запустить", width=110,
            fg_color=t["success"], hover_color=t["success"],
            font=self._font_bold, command=self.start_server)
        self.btn_start.pack(side="left", padx=SPACE_XS)
        Tooltip(self.btn_start, "Запустить сервер (F9)")

        self.btn_stop = self._button(
            self.topbar, text="⏹ Остановить", width=110,
            fg_color=t["danger"], hover_color=t["danger"],
            font=self._font_bold, command=self.stop_server)
        self.btn_stop.pack(side="left", padx=SPACE_XS)
        Tooltip(self.btn_stop, "Остановить сервер (F10)")

        self.btn_restart = self._button(
            self.topbar, text="🔄", width=40, command=self._restart_server)
        self.btn_restart.pack(side="left", padx=SPACE_XS)
        Tooltip(self.btn_restart, "Перезапустить сервер")

        self.btn_refresh = self._button(
            self.topbar, text="↻", width=40, command=self.refresh_all)
        self.btn_refresh.pack(side="left", padx=SPACE_XS)
        Tooltip(self.btn_refresh, "Обновить всё (F5)")

        # ---- статус-пилюля ----
        self.status_pill = tk.Frame(self.topbar, bg=t["panel"],
                                     padx=SPACE_MD, pady=SPACE_SM,
                                     highlightthickness=0)
        self.status_pill.pack(side="right")
        self.status_dot = tk.Canvas(self.status_pill, width=12, height=12,
                                     bg=t["panel"], highlightthickness=0)
        self.status_dot.pack(side="left")
        self._dot_id = self.status_dot.create_oval(2, 2, 10, 10,
                                                    fill=t["warning"], outline="")
        self.status_label = tk.Label(self.status_pill, text="stopped",
                                      bg=t["panel"], fg=t["fg"],
                                      font=(self._font_family, self._font_size, "bold"))
        self.status_label.pack(side="left", padx=(SPACE_SM, SPACE_MD))
        self.status_meta = tk.Label(self.status_pill, text="",
                                     bg=t["panel"], fg=t["fg_muted"],
                                     font=(self._font_family, self._font_size - 1))
        self.status_meta.pack(side="left")
        self.status_pill.bind("<Double-1>", lambda e: self._show_quick_actions())
        Tooltip(self.status_pill, "Двойной клик — быстрые действия")

        # ---- body ----
        self.body = self._frame(self.root)
        self.body.pack(fill="both", expand=True, padx=SPACE_MD, pady=SPACE_MD)

        self.sidebar = ctk.CTkFrame(self.body, fg_color=t["panel"], width=200,
                                     corner_radius=PAD)
        self.sidebar.pack(side="left", fill="y", padx=(0, SPACE_MD))
        self.sidebar.pack_propagate(False)

        self.content = self._frame(self.body)
        self.content.pack(side="left", fill="both", expand=True)

        tabs = [
            ("dashboard", "Дашборд"),
            ("files", "Файлы"),
            ("props", "Свойства"),
            ("mods", "Моды"),
            ("console", "Консоль"),
            ("players", "Игроки"),
            ("settings", "Настройки"),
        ]
        for key, label in tabs:
            btn = self._button(
                self.sidebar, text=label, anchor="w",
                fg_color="transparent", text_color=t["fg"],
                hover_color=t["panel_alt"], font=self._font_bold,
                command=lambda k=key: self._switch_tab(k))
            btn.pack(fill="x", padx=SPACE_SM, pady=SPACE_XS)
            self._tab_buttons[key] = btn

        for key, _ in tabs:
            frame = self._frame(self.content)
            self._tab_frames[key] = frame

        self._build_dashboard(self._tab_frames["dashboard"])
        self._build_files_tab(self._tab_frames["files"])
        self._build_properties_tab(self._tab_frames["props"])
        self._build_mods_tab(self._tab_frames["mods"])
        self._build_console_tab(self._tab_frames["console"])
        self._build_players_tab(self._tab_frames["players"])
        self._build_settings_tab(self._tab_frames["settings"])

        self._switch_tab("dashboard")
        self._monitor_job = self.root.after(2000, self._monitor_tick)

    def _switch_tab(self, key: str):
        for frame in self._tab_frames.values():
            frame.pack_forget()
        self._tab_frames[key].pack(fill="both", expand=True)
        self._current_tab = key
        self._apply_sidebar_colors()
        if key == "players":
            self.refresh_players()
        elif key == "console":
            if self.console_autoscroll.get():
                self.console_text.see(tk.END)
            self.console_input.focus_set()
            self._console_new_lines = 0
            self._update_tab_badges()

    def _apply_sidebar_colors(self):
        t = self.theme
        try:
            self.sidebar.configure(fg_color=t["panel"])
            for k, btn in self._tab_buttons.items():
                btn.configure(fg_color="transparent",
                              text_color=t["fg"],
                              hover_color=t["panel_alt"])
            if self._current_tab in self._tab_buttons:
                self._tab_buttons[self._current_tab].configure(
                    fg_color=t["accent"], text_color="#ffffff")
        except Exception:
            pass

    # ============ widgets factory ============

    def _frame(self, parent, **kwargs):
        kwargs.setdefault("fg_color", self.theme["bg"])
        kwargs.setdefault("corner_radius", 0)
        return ctk.CTkFrame(parent, **kwargs)

    def _button(self, parent, **kwargs):
        kwargs.setdefault("font", self._font)
        return ctk.CTkButton(parent, **kwargs)

    def _label(self, parent, **kwargs):
        kwargs.setdefault("font", self._font)
        return ctk.CTkLabel(parent, **kwargs)

    def _entry(self, parent, **kwargs):
        kwargs.setdefault("font", self._font)
        return ctk.CTkEntry(parent, **kwargs)

    def _combo(self, parent, **kwargs):
        kwargs.setdefault("font", self._font)
        return ctk.CTkComboBox(parent, **kwargs)

    def _option_menu(self, parent, **kwargs):
        kwargs.setdefault("font", self._font)
        return ctk.CTkOptionMenu(parent, **kwargs)

    def _checkbox(self, parent, **kwargs):
        kwargs.setdefault("font", self._font)
        return ctk.CTkCheckBox(parent, **kwargs)

    def _tabview(self, parent, **kwargs):
        return ctk.CTkTabview(parent, **kwargs)

    def _progress(self, parent):
        return ctk.CTkProgressBar(parent, mode="indeterminate")

    def _toplevel(self, title: str, geometry: str | None = None,
                  grab: bool = False):
        t = self.theme
        win = ctk.CTkToplevel(self.root)
        win.title(title)
        if geometry:
            win.geometry(geometry)
        win.configure(fg_color=t["bg"])
        if grab:
            win.transient(self.root)
            win.grab_set()
        return win

    def _make_card(self, parent, title: str = "") -> ctk.CTkFrame:
        t = self.theme
        card = ctk.CTkFrame(parent, fg_color=t["panel"], corner_radius=PAD)
        self._cards.append(card)
        if title:
            ctk.CTkLabel(card, text=title, font=self._font_bold,
                         text_color=t["accent2"]).pack(
                anchor="w", padx=SPACE_MD, pady=(SPACE_SM, 0))
        return card

    def _make_text(self, parent, **kwargs) -> tk.Text:
        t = self.theme
        defaults = dict(bg=t["entry_bg"], fg=t["entry_fg"], relief="flat",
                        font=self._font_mono, bd=0,
                        selectbackground=t["select_bg"],
                        selectforeground=t["select_fg"])
        defaults.update(kwargs)
        text = tk.Text(parent, **defaults)
        text.configure(state="disabled")
        self._text_widgets.append(text)
        return text

    # ============ menu ============

    def _show_main_menu(self):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="➕  Добавить сервер…",
                         accelerator="Ctrl+N", command=self.add_server)
        menu.add_command(label="✏  Переименовать сервер…", command=self.rename_server)
        menu.add_command(label="🗑  Удалить сервер…", command=self.remove_server)
        menu.add_separator()
        menu.add_command(label="📂  Открыть папку сервера",
                         accelerator="Ctrl+O", command=self._open_server_folder)
        menu.add_separator()
        menu.add_command(label="📥  Экспорт конфига…", command=self._export_config)
        menu.add_command(label="📤  Импорт конфига…", command=self._import_config)
        menu.add_separator()
        menu.add_command(label="❓  О программе", command=self._show_about)
        menu.add_command(label="⌨  Горячие клавиши", command=self._show_hotkeys)
        menu.add_separator()
        menu.add_command(label="🚪  Выход",
                         accelerator="Ctrl+Q", command=self._on_close)
        try:
            x = self.btn_menu.winfo_rootx()
            y = self.btn_menu.winfo_rooty() + self.btn_menu.winfo_height()
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _show_quick_actions(self):
        t = self.theme
        win = self._toplevel("Быстрые действия", "320x260")
        self._label(win, text=f"Сервер: {self.current_server_name or '—'}",
                    font=self._font_bold,
                    text_color=t["fg"]).pack(pady=SPACE_MD)
        for text, cmd, color in [
            ("▶ Запустить", self.start_server, t["success"]),
            ("⏹ Остановить", self.stop_server, t["danger"]),
            ("🔄 Перезапустить", self._restart_server, None),
            ("💾 Бэкап мира", self.create_backup, None),
            ("📂 Открыть папку", self._open_server_folder, None),
        ]:
            self._button(win, text=text,
                         fg_color=color if color else t["panel_alt"],
                         hover_color=color if color else t["border"],
                         command=lambda c=cmd: (win.destroy(), c())
                         ).pack(fill="x", padx=SPACE_MD, pady=SPACE_XS)

    # ============ servers ============

    def rename_server(self):
        """Переименовать текущий сервер в списке."""
        old = self.current_server_name
        if not old:
            Toast(self.root, "Сервер не выбран.", "warning")
            return
        from tkinter import simpledialog
        new = simpledialog.askstring("Переименовать сервер",
                                      "Новое имя:",
                                      initialvalue=old)
        if not new or new == old:
            return
        new = new.strip()
        if new in self.servers:
            Toast(self.root, "Сервер с таким именем уже есть.", "warning")
            return
        self.servers[new] = self.servers.pop(old)
        self.config["servers"] = self.servers
        self._save_config()
        self.server_combo.configure(values=list(self.servers.keys()))
        self.server_combo.set(new)
        self.current_server_name = new
        self.root.title(f"Lurst's Minecraft Server Controller — {new}")
        Toast(self.root, f"Переименовано: {old} → {new}", "success")

    def update_server(self):
        name = self.server_combo.get()
        if not name or name not in self.servers:
            return
        self.current_server_name = name
        self.current_server_path = self._server_path(name)
        self.root.title(f"Lurst's Minecraft Server Controller — {name}")
        self._current_dir = self.current_server_path
        self._files_history.clear()
        self._level_name_cache = None
        self.refresh_files()
        self.load_properties()
        self.refresh_mods()
        self.refresh_console()
        self.refresh_players()
        self._update_info()
        self._update_status_pill(
            self.server_manager.is_running(name))
        self._update_server_launch_var()

    def remove_server(self):
        name = self.server_combo.get()
        if not name:
            return
        if not messagebox.askyesno("Удалить сервер", f"Удалить '{name}' из списка?"):
            return
        self.servers.pop(name, None)
        self.config["servers"] = self.servers
        self._save_config()
        self.server_combo.configure(values=list(self.servers.keys()))
        if self.servers:
            first = next(iter(self.servers))
            self.server_combo.set(first)
            self.update_server()
        else:
            self.current_server_name = None
            self.current_server_path = None
            self.root.title("Lurst's Minecraft Server Controller")
            self.refresh_files()
            self.refresh_console()
        Toast(self.root, f"Сервер '{name}' удалён.", "info")

    def _export_config(self):
        target = filedialog.asksaveasfilename(
            defaultextension=".json", initialfile="SC_export.json",
            filetypes=[("JSON", "*.json")])
        if not target:
            return
        try:
            with open(target, "w", encoding="utf-8") as f:
                json.dump(self.config, f, sort_keys=True, indent=2,
                          ensure_ascii=False)
            Toast(self.root, "Конфиг экспортирован.", "success")
        except Exception as e:
            Toast(self.root, f"Экспорт не удался: {e}", "error")

    def _import_config(self):
        src = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not src:
            return
        try:
            with open(src, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "servers" not in data:
                raise ValueError("Нет ключа servers")
            self.config.update(data)
            self.servers = data["servers"]
            self.optional_values = data.get("optional_val", self.optional_values)
            self.app_settings.update(data.get("app", {}))
            self._save_config()
            self.server_combo.configure(values=list(self.servers.keys()))
            if self.servers:
                first = next(iter(self.servers))
                self.server_combo.set(first)
                self.update_server()
            Toast(self.root, "Конфиг импортирован.", "success")
        except Exception as e:
            Toast(self.root, f"Импорт не удался: {e}", "error")

    # ============ server control ============

    def start_server(self):
        if not self.current_server_path:
            Toast(self.root, "Сервер не выбран.", "error")
            return
        name = self.current_server_name
        launch = self._get_launch_command(name)
        if not launch:
            Toast(self.root, "Не удалось определить команду запуска. "
                             "Укажите её в Настройках.", "error")
            return
        ok, err = self.server_manager.start(
            name, self.current_server_path, launch,
            watchdog_enabled=bool(self.app_settings.get("watchdog", False)))
        if not ok:
            Toast(self.root, f"Не удалось запустить: {err}", "error")
            return
        self._clear_console()
        self._append_console(f"[консоль] запуск: {' '.join(launch)}\n")
        Utils.log_action(f"Запуск сервера {name}")

    def _restart_server(self):
        name = self.current_server_name
        if not name or not self.server_manager.is_running(name):
            Toast(self.root, "Сервер не запущен.", "info")
            return
        self._intentional_restart = True

        def worker():
            self.server_manager.stop(name)
            import time as _t
            _t.sleep(1.5)
            self.root.after(0, self.start_server)

        import threading as _th
        _th.Thread(target=worker, daemon=True).start()

    def stop_server(self, silent: bool = False):
        name = self.current_server_name
        if not name or not self.server_manager.is_running(name):
            if not silent:
                Toast(self.root, "Сервер не запущен.", "info")
            return
        self._append_console("[консоль] отправка save-all + stop…\n")

        def worker():
            self.server_manager.stop(name)
            self._schedule_ui(self._finalize_stop)

        import threading as _th
        _th.Thread(target=worker, daemon=True).start()

    def _finalize_stop(self):
        self._set_console_status("сервер остановлен")
        Utils.log_action(f"Остановка сервера {self.current_server_name}")
        Toast(self.root, "Сервер остановлен.", "info")

    def create_backup(self):
        if not self.current_server_path:
            return
        world = os.path.join(self.current_server_path, self._level_name())
        if not os.path.isdir(world):
            Toast(self.root, "Папка мира не найдена.", "error")
            return
        progress = self._make_progress("Создание бэкапа…")
        import shutil as _sh
        import threading as _th

        def worker():
            try:
                backup_dir = os.path.join(self.current_server_path, "backups")
                os.makedirs(backup_dir, exist_ok=True)
                name = f"world_backup_{date.today()}_{datetime.now().strftime('%H%M%S')}"
                archive = _sh.make_archive(os.path.join(backup_dir, name),
                                            "zip", world)
                self._schedule_ui(lambda: (progress.destroy(),
                                            Toast(self.root,
                                                  f"Бэкап: {os.path.basename(archive)}",
                                                  "success"),
                                            self.refresh_files()))
            except Exception as e:
                self._schedule_ui(lambda: (progress.destroy(),
                                            Toast(self.root,
                                                  f"Бэкап не удался: {e}",
                                                  "error")))
        _th.Thread(target=worker, daemon=True).start()

    # ============ misc ============

    def refresh_all(self):
        self.refresh_files()
        self.load_properties()
        self.refresh_mods()
        self.refresh_console()
        self.refresh_players()
        self._update_info()
        self._update_metrics()

    def _bind_hotkeys(self):
        self.root.bind("<F5>", lambda e: self.refresh_all())
        self.root.bind("<F9>", lambda e: self.start_server())
        self.root.bind("<F10>", lambda e: self.stop_server())
        self.root.bind("<Control-s>", lambda e: self.save_properties())
        self.root.bind("<Control-p>", lambda e: self._switch_tab("props"))
        self.root.bind("<Control-n>", lambda e: self.add_server())
        self.root.bind("<Control-o>", lambda e: self._open_server_folder())
        self.root.bind("<Control-q>", lambda e: self._on_close())
        self.root.bind("<Control-Tab>", lambda e: self._next_tab())
        self.root.bind("<Escape>", lambda e: self._focus_clear())

    def _next_tab(self):
        keys = list(self._tab_frames.keys())
        try:
            idx = keys.index(self._current_tab)
            self._switch_tab(keys[(idx + 1) % len(keys)])
        except ValueError:
            pass

    def _focus_clear(self):
        try:
            self.root.focus_set()
        except Exception:
            pass

    def _show_about(self):
        messagebox.showinfo(
            "О программе",
            "Lurst's Minecraft Server Controller\n0.3\n\n"
            "Управление локальными серверами Minecraft\n\n"
            "Поддержать студента) "
            "https://www.tbank-online.com/rm/r_eMbwwROhmx.wrqaOjpuLv/wjLZB6066")

    def _show_hotkeys(self):
        messagebox.showinfo(
            "Горячие клавиши",
            "F5 — обновить всё\nF9 — запустить\nF10 — остановить\n"
            "Ctrl+S — сохранить свойства\nCtrl+P — свойства\n"
            "Ctrl+N — добавить сервер\nCtrl+O — открыть папку\n"
            "Ctrl+Tab — следующая вкладка\nEsc — снять фокус\n"
            "Ctrl+Q — выход")

    def _on_close(self):
        try:
            if self.current_server_name and \
                    self.server_manager.is_running(self.current_server_name):
                if messagebox.askyesno(
                        "Выход",
                        "Сервер запущен.\nОтправить save-all + stop и выйти?"):
                    self.server_manager.stop(self.current_server_name, timeout=15)
        except Exception:
            pass
        if self._monitor_job:
            try:
                self.root.after_cancel(self._monitor_job)
            except Exception:
                pass
        self.root.destroy()