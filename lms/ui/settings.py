"""Вкладка «Настройки» — с ПОЧИНЕННЫМ изменением шрифта.

Причина старого бага: IntVar.trace_add срабатывал на каждое нажатие,
и как только поле очищалось, int('') падал и значение сбрасывалось.

Решение: НЕ валидируем на каждый keystroke. Читаем значение ТОЛЬКО
при нажатии «Применить и сохранить»; если оно некорректное — toast.
Поле теперь CTkEntry без trace-валидации, ввод свободный.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from ..config import CONFIG_PATH, DATA_DIR, THEMES
from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, Toast


class SettingsMixin:
    def _build_settings_tab(self, f):
        t = self.theme
        f.columnconfigure(1, weight=1)
        self._settings_row = 0

        # ---- global ----
        self._setting_row(f, "Тема:")
        self.theme_var = tk.StringVar(value=self.theme_name)
        self._option_menu(f, variable=self.theme_var,
                          values=list(THEMES.keys()),
                          command=lambda v: self._apply_theme(v),
                          font=self._font
                          ).grid(row=self._settings_row - 1, column=1,
                                 sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self._setting_row(f, "Размер шрифта (8–24):")
        self.font_size_var = tk.StringVar(
            value=str(int(self.app_settings.get("font_size", 12))))
        # ВАЖНО: никакого trace_add — пользователь может стереть поле
        self._entry(f, textvariable=self.font_size_var, width=80,
                    font=self._font
                    ).grid(row=self._settings_row - 1, column=1,
                           sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self.confirm_delete_var = tk.BooleanVar(
            value=bool(self.app_settings.get("confirm_delete", True)))
        self._checkbox(f, text="Подтверждать удаление",
                       variable=self.confirm_delete_var, font=self._font
                       ).grid(row=self._next_row(), column=0, columnspan=2,
                              sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self.auto_backup_var = tk.BooleanVar(
            value=bool(self.app_settings.get("auto_backup_properties", True)))
        self._checkbox(f, text="Авто-бэкап server.properties",
                       variable=self.auto_backup_var, font=self._font
                       ).grid(row=self._next_row(), column=0, columnspan=2,
                              sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self.watchdog_var = tk.BooleanVar(
            value=bool(self.app_settings.get("watchdog", False)))
        self._checkbox(f, text="Watchdog (перезапуск при краше)",
                       variable=self.watchdog_var, font=self._font
                       ).grid(row=self._next_row(), column=0, columnspan=2,
                              sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self.auto_start_var = tk.BooleanVar(
            value=bool(self.app_settings.get("auto_start", False)))
        self._checkbox(f, text="Запускать сервер при старте программы",
                       variable=self.auto_start_var, font=self._font
                       ).grid(row=self._next_row(), column=0, columnspan=2,
                              sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self._button(f, text="Применить и сохранить",
                     command=self._save_app_settings,
                     fg_color=t["accent"], hover_color=t["accent_hover"],
                     font=self._font_bold
                     ).grid(row=self._next_row(), column=0, columnspan=2,
                            sticky="w", padx=SPACE_SM,
                            pady=(SPACE_MD, SPACE_SM))

        self._separator(f)

        # ---- per-server ----
        self.server_section_label = self._label(
            f, text=f"Сервер: {self.current_server_name or '—'}",
            text_color=t["accent2"], font=self._font_bold)
        self.server_section_label.grid(row=self._next_row(), column=0,
                                        columnspan=2, sticky="w",
                                        padx=SPACE_SM, pady=SPACE_XS)

        self.server_path_label = self._label(
            f, text=f"Путь: {self.current_server_path or '—'}",
            text_color=t["fg_muted"], font=self._font)
        self.server_path_label.grid(row=self._next_row(), column=0,
                                     columnspan=2, sticky="w",
                                     padx=SPACE_SM, pady=SPACE_XS)

        self._setting_row(f, "Команда запуска:")
        self.server_launch_var = tk.StringVar()
        self._entry(f, textvariable=self.server_launch_var,
                    font=self._font_mono
                    ).grid(row=self._settings_row - 1, column=1,
                           sticky="ew", padx=SPACE_SM, pady=SPACE_XS)
        self._update_server_launch_var()

        launch_btns = self._frame(f, fg_color="transparent")
        launch_btns.grid(row=self._next_row(), column=0, columnspan=2,
                          sticky="w", padx=SPACE_SM, pady=SPACE_XS)
        self._button(launch_btns, text="Авто", command=self._autodetect_launch,
                     font=self._font, width=80
                     ).pack(side="left", padx=(0, SPACE_XS))
        self._button(launch_btns, text="Сохранить настройки сервера",
                     command=self._save_server_settings,
                     font=self._font_bold).pack(side="left")

        self._separator(f)

        # ---- RCON ----
        self._setting_row(f, "RCON host:")
        self.rcon_host_var = tk.StringVar(value=self.rcon_cfg.get("host", ""))
        self._entry(f, textvariable=self.rcon_host_var,
                    font=self._font
                    ).grid(row=self._settings_row - 1, column=1,
                           sticky="ew", padx=SPACE_SM, pady=SPACE_XS)

        self._setting_row(f, "RCON port:")
        self.rcon_port_var = tk.StringVar(
            value=str(int(self.rcon_cfg.get("port", 25575))))
        self._entry(f, textvariable=self.rcon_port_var, width=100,
                    font=self._font
                    ).grid(row=self._settings_row - 1, column=1,
                           sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self._setting_row(f, "RCON password:")
        self.rcon_pass_var = tk.StringVar(value=self.rcon_cfg.get("password", ""))
        self._entry(f, textvariable=self.rcon_pass_var, show="*",
                    font=self._font
                    ).grid(row=self._settings_row - 1, column=1,
                           sticky="ew", padx=SPACE_SM, pady=SPACE_XS)

        self._button(f, text="Сохранить RCON", command=self._save_rcon,
                     font=self._font
                     ).grid(row=self._next_row(), column=0, columnspan=2,
                            sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        self._separator(f)

        # ---- config ----
        self._setting_row(f, "Конфиг:")
        self._label(f, text=CONFIG_PATH, text_color=t["accent2"],
                    font=self._font
                    ).grid(row=self._settings_row - 1, column=1,
                           sticky="w", padx=SPACE_SM, pady=SPACE_XS)
        self._button(f, text="Открыть папку",
                     command=lambda: self._open_path(DATA_DIR), font=self._font
                     ).grid(row=self._next_row(), column=0, columnspan=2,
                            sticky="w", padx=SPACE_SM, pady=SPACE_XS)

        io_frame = self._frame(f, fg_color="transparent")
        io_frame.grid(row=self._next_row(), column=0, columnspan=2,
                       sticky="w", padx=SPACE_SM, pady=SPACE_XS)
        self._button(io_frame, text="📥 Экспорт конфига…",
                     command=self._export_config, font=self._font
                     ).pack(side="left", padx=(0, SPACE_XS))
        self._button(io_frame, text="📤 Импорт конфига…",
                     command=self._import_config, font=self._font
                     ).pack(side="left")

    # ---- row helpers ----
    def _next_row(self) -> int:
        self._settings_row += 1
        return self._settings_row - 1

    def _setting_row(self, f, label_text: str):
        self._label(f, text=label_text, text_color=self.theme["fg"],
                    font=self._font
                    ).grid(row=self._next_row(), column=0, sticky="w",
                           padx=SPACE_SM, pady=SPACE_XS)

    def _separator(self, f):
        self._frame(f, height=1, fg_color=self.theme["border"]
                    ).grid(row=self._next_row(), column=0, columnspan=2,
                           sticky="ew", pady=SPACE_SM)

    def _update_server_launch_var(self):
        if not hasattr(self, "server_launch_var"):
            return
        try:
            launch = self._get_launch_command(self.current_server_name) \
                if self.current_server_name else None
            self.server_launch_var.set(self._format_launch(launch))
            if hasattr(self, "server_section_label"):
                self.server_section_label.configure(
                    text=f"Сервер: {self.current_server_name or '—'}")
            if hasattr(self, "server_path_label"):
                self.server_path_label.configure(
                    text=f"Путь: {self.current_server_path or '—'}")
        except Exception:
            pass

    # ---- validation (только при сохранении) ----
    def _save_app_settings(self):
        # ----- шрифт -----
        raw = (self.font_size_var.get() or "").strip()
        old_font = self._font_size
        new_font = old_font
        if raw:
            try:
                candidate = int(raw)
                if 8 <= candidate <= 24:
                    new_font = candidate
                else:
                    Toast(self.root, "Размер шрифта: 8–24. Оставляю старый.",
                          "warning")
            except ValueError:
                Toast(self.root, "Размер шрифта должен быть числом. Оставляю старый.",
                      "warning")
        # нормализуем поле обратно
        self.font_size_var.set(str(new_font))

        self._font_size = new_font
        self.app_settings["font_size"] = new_font
        self.app_settings["confirm_delete"] = bool(self.confirm_delete_var.get())
        self.app_settings["auto_backup_properties"] = bool(self.auto_backup_var.get())
        self.app_settings["watchdog"] = bool(self.watchdog_var.get())
        self.app_settings["auto_start"] = bool(self.auto_start_var.get())
        self.config["app"] = self.app_settings
        self._save_config()

        if new_font != old_font:
            Toast(self.root, f"Шрифт: {new_font}. Пересобираю интерфейс…", "info")
            self._rebuild_ui()
        else:
            Toast(self.root, "Настройки сохранены.", "success")

    def _save_server_settings(self):
        name = self.current_server_name
        if not name:
            Toast(self.root, "Сервер не выбран.", "warning")
            return
        s = self.servers.get(name)
        if not isinstance(s, dict):
            Toast(self.root, "Некорректная запись сервера.", "error")
            return
        launch_text = (self.server_launch_var.get() or "").strip()
        s["launch"] = self._parse_launch(launch_text)
        self.config["servers"] = self.servers
        self._save_config()
        Toast(self.root, "Настройки сервера сохранены.", "success")

    def _autodetect_launch(self):
        from ..utils import detect_launch_command
        cmd = detect_launch_command(self.current_server_path or "")
        if not cmd:
            Toast(self.root, "Не удалось определить команду запуска.", "warning")
            return
        self.server_launch_var.set(self._format_launch(cmd))
        Toast(self.root, "Команда определена. Не забудьте сохранить.", "info")

    def _save_rcon(self):
        raw_port = (self.rcon_port_var.get() or "").strip()
        try:
            port = int(raw_port)
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            Toast(self.root, "Порт RCON: 1–65535.", "warning")
            self.rcon_port_var.set(str(int(self.rcon_cfg.get("port", 25575))))
            return
        self.rcon_cfg["host"] = self.rcon_host_var.get().strip() or "127.0.0.1"
        self.rcon_cfg["port"] = port
        self.rcon_cfg["password"] = self.rcon_pass_var.get()
        self.config["rcon"] = self.rcon_cfg
        self._save_config()
        from ..rcon import RconClient
        self._global_rcon = RconClient(self.rcon_cfg["host"], self.rcon_cfg["port"],
                                        self.rcon_cfg["password"])
        self._per_rcon = None
        self._per_rcon_key = None
        Toast(self.root, "Настройки RCON сохранены.", "success")