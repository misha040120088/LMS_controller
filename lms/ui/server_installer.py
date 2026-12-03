"""Диалог создания сервера с выбором типа и версии (каскадный выбор)."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from ..server_downloader import (
    SERVER_TYPES, get_vanilla_versions, get_fabric_versions,
    get_forge_versions, install_vanilla, install_fabric, install_forge,
)
from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, Toast


class ServerInstallerMixin:
    def add_server(self):
        """Показываем диалог выбора способа создания."""
        win = self._toplevel("Добавить сервер", "520x480", grab=True)
        t = self.theme

        self._label(win, text="Способ создания:", font=self._font_bold,
                    text_color=t["accent2"]).pack(anchor="w", padx=SPACE_MD,
                                                   pady=(SPACE_MD, SPACE_SM))

        # ---- вариант 1: существующая папка ----
        self._button(
            win, text="📂 Указать существующую папку сервера",
            font=self._font, fg_color=t["panel_alt"],
            hover_color=t["border"],
            command=lambda: (win.destroy(), self._add_server_existing())
        ).pack(fill="x", padx=SPACE_MD, pady=SPACE_XS)

        self._label(win, text="— или скачать новый —", font=self._font,
                    text_color=t["fg_muted"]).pack(pady=SPACE_SM)

        # ---- вариант 2: скачать ----
        self.install_type_var = tk.StringVar(value="vanilla")
        type_frame = self._frame(win)
        type_frame.pack(fill="x", padx=SPACE_MD, pady=SPACE_XS)
        self._install_type_buttons = {}
        for st in SERVER_TYPES:
            btn = self._button(
                type_frame, text=st.name, width=100,
                font=self._font_bold if st.id == "vanilla" else self._font,
                fg_color=t["accent"] if st.id == "vanilla" else t["panel_alt"],
                hover_color=t["accent_hover"] if st.id == "vanilla" else t["border"],
                command=lambda sid=st.id: self._select_install_type(sid)
            )
            btn.pack(side="left", padx=SPACE_XS)
            self._install_type_buttons[st.id] = btn

        # 1. Выбор версии Minecraft
        self._label(win, text="1. Версия Minecraft:", font=self._font,
                    text_color=t["fg"]).pack(anchor="w", padx=SPACE_MD,
                                              pady=(SPACE_SM, 0))
        self.mc_version_var = tk.StringVar()
        self.mc_version_combo = self._combo(win, variable=self.mc_version_var,
                                             values=[], font=self._font,
                                             command=lambda _v: self._on_mc_version_selected())
        self.mc_version_combo.pack(fill="x", padx=SPACE_MD, pady=SPACE_XS)

        # 2. Выбор версии загрузчика
        self._label(win, text="2. Версия загрузчика:", font=self._font,
                    text_color=t["fg"]).pack(anchor="w", padx=SPACE_MD,
                                              pady=(SPACE_SM, 0))
        self.loader_version_var = tk.StringVar()
        self.loader_version_combo = self._combo(win, variable=self.loader_version_var,
                                                 values=[], font=self._font)
        self.loader_version_combo.pack(fill="x", padx=SPACE_MD, pady=SPACE_XS)
        # Изначально для Vanilla выбор загрузчика не нужен
        self.loader_version_combo.configure(state="disabled")

        self._button(win, text="⬇ Скачать и установить", font=self._font_bold,
                     fg_color=t["success"], hover_color=t["success"],
                     command=lambda: (win.destroy(), self._do_install())
                     ).pack(fill="x", padx=SPACE_MD, pady=(SPACE_MD, SPACE_XS))

        # Загружаем начальные версии
        self._load_minecraft_versions("vanilla")

    def _select_install_type(self, type_id: str):
        self.install_type_var.set(type_id)
        for sid, btn in self._install_type_buttons.items():
            active = sid == type_id
            btn.configure(
                fg_color=self.theme["accent"] if active else self.theme["panel_alt"],
                hover_color=self.theme["accent_hover"] if active else self.theme["border"],
                font=self._font_bold if active else self._font,
            )
        # Сбрасываем и перезагружаем версии MC для нового типа
        self.mc_version_combo.configure(values=["Загрузка…"])
        self.mc_version_var.set("Загрузка…")
        self.loader_version_combo.configure(values=[], state="disabled")
        self.loader_version_var.set("")
        self._load_minecraft_versions(type_id)

    def _load_minecraft_versions(self, type_id: str):
        def worker():
            try:
                if type_id == "vanilla":
                    versions = get_vanilla_versions()
                elif type_id == "fabric":
                    versions = get_fabric_versions()  # Возвращает версии MC с флагом stable
                elif type_id in ("forge", "neoforge"):
                    # Для Forge/NeoForge используем известные версии MC
                    versions = get_forge_versions()
                else:
                    versions = []
                ids = [v["id"] for v in versions if v.get("id")]
                self.root.after(0, lambda: self._set_mc_versions(ids))
            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda msg=error_msg: self._set_mc_versions([], msg))

        threading.Thread(target=worker, daemon=True).start()

    def _set_mc_versions(self, ids: list[str], error: str = ""):
        try:
            if error:
                self.mc_version_combo.configure(values=["Ошибка: " + error[:60]])
                self.mc_version_var.set("")
                return
            if not ids:
                self.mc_version_combo.configure(values=["— нет версий —"])
                self.mc_version_var.set("")
                return
            self.mc_version_combo.configure(values=ids)
            self.mc_version_var.set(ids[0])
            self._on_mc_version_selected()  # Автоматически загружаем загрузчики
        except Exception:
            pass

    def _on_mc_version_selected(self):
        """Вызывается при выборе версии MC. Загружает версии загрузчика."""
        type_id = self.install_type_var.get()
        mc_version = self.mc_version_var.get()
        if not mc_version or mc_version.startswith(("Ошибка", "Загрузка", "—")):
            return

        if type_id == "vanilla":
            self.loader_version_combo.configure(state="disabled", values=[])
            self.loader_version_var.set("")
            return

        self.loader_version_combo.configure(state="normal", values=["Загрузка…"])
        self.loader_version_var.set("Загрузка…")

        def worker():
            try:
                loader_versions = []
                if type_id == "fabric":
                    # Запрос к Fabric Meta API для получения версий загрузчика для данной MC
                    import json, urllib.request
                    url = f"https://meta.fabricmc.net/v2/versions/loader/{mc_version}"
                    req = urllib.request.Request(url, headers={"User-Agent": "LMS-Controller/0.4"})
                    with urllib.request.urlopen(req, timeout=10) as r:
                        data = json.loads(r.read().decode("utf-8"))
                    loader_versions = [item["loader"]["version"] for item in data]
                elif type_id in ("forge", "neoforge"):
                    # Для Forge/NeoForge показываем одну (рекомендованную) версию или список
                    # В упрощённом виде используем функцию из server_downloader
                    from ..server_downloader import get_forge_versions
                    # Для простоты используем уже полученный список, но можно сделать отдельный запрос
                    forge_data = get_forge_versions()
                    # Находим запись для нашей MC версии
                    for item in forge_data:
                        if item["id"] == mc_version:
                            loader_versions = [item.get("forge") or item.get("neoforge") or "latest"]
                            break
                    if not loader_versions:
                        loader_versions = ["latest"]

                self.root.after(0, lambda: self._set_loader_versions(loader_versions))
            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda msg=error_msg: self._set_loader_versions([], msg))

        threading.Thread(target=worker, daemon=True).start()

    def _set_loader_versions(self, versions: list[str], error: str = ""):
        try:
            if error:
                self.loader_version_combo.configure(values=["Ошибка: " + error[:60]])
                self.loader_version_var.set("")
                return
            if not versions:
                self.loader_version_combo.configure(values=["— нет версий —"])
                self.loader_version_var.set("")
                return
            self.loader_version_combo.configure(values=versions)
            self.loader_version_var.set(versions[0])
        except Exception:
            pass

    def _do_install(self):
        type_id = self.install_type_var.get()
        mc_version = self.mc_version_var.get()
        loader_version = self.loader_version_var.get()

        if not mc_version or mc_version.startswith(("Ошибка", "Загрузка", "—")):
            Toast(self.root, "Выберите версию Minecraft.", "warning")
            return
        if type_id != "vanilla" and (not loader_version or loader_version.startswith(("Ошибка", "Загрузка", "—"))):
            Toast(self.root, "Выберите версию загрузчика.", "warning")
            return

        name = self._ask_server_name(type_id, mc_version)
        if not name:
            return

        dest = filedialog.askdirectory(title="Куда установить сервер?")
        if not dest:
            return
        server_dir = os.path.join(dest, name)
        if os.path.exists(server_dir) and os.listdir(server_dir):
            if not messagebox.askyesno("Папка не пуста",
                                        f"{server_dir}\nуже существует и не пуста. Продолжить?"):
                return
        os.makedirs(server_dir, exist_ok=True)

        progress_win = self._toplevel("Установка…", "400x140", grab=True)
        status_label = self._label(progress_win, text="Подготовка…",
                                    font=self._font, text_color=self.theme["fg"])
        status_label.pack(pady=SPACE_MD)
        pb = self._progress(progress_win)
        pb.pack(fill="x", padx=SPACE_MD)
        pb.start()

        def progress_cb(msg: str):
            self.root.after(0, lambda: status_label.configure(text=msg[:80]))

        def worker():
            try:
                if type_id == "vanilla":
                    install_vanilla(mc_version, server_dir, progress_cb)
                elif type_id == "fabric":
                    install_fabric(mc_version, server_dir, progress_cb)  # Использует последний загрузчик
                elif type_id in ("forge", "neoforge"):
                    install_forge(mc_version, server_dir,
                                  neoforge=(type_id == "neoforge"),
                                  progress=progress_cb)

                self.root.after(0, lambda: (
                    progress_win.destroy(),
                    self._finish_install(name, server_dir)
                ))
            except Exception as e:
                error_msg = str(e)  # <-- ИСПРАВЛЕНИЕ ОШИБКИ NameError
                self.root.after(0, lambda msg=error_msg: (
                    progress_win.destroy(),
                    Toast(self.root, f"Ошибка установки: {msg}", "error")
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _ask_server_name(self, type_id: str, version: str) -> str | None:
        from tkinter import simpledialog
        default = f"{type_id}-{version}"
        name = simpledialog.askstring("Имя сервера", "Введите имя для списка:",
                                       initialvalue=default)
        if not name:
            return None
        name = name.strip()
        if name in self.servers:
            Toast(self.root, "Сервер с таким именем уже есть.", "warning")
            return None
        return name

    def _finish_install(self, name: str, path: str):
        self.servers[name] = {"path": path, "launch": None, "rcon": None}
        self.config["servers"] = self.servers
        self._save_config()
        self.server_combo.configure(values=list(self.servers.keys()))
        self.server_combo.set(name)
        self.update_server()
        Toast(self.root, f"Сервер '{name}' установлен и добавлен.", "success")

    def _add_server_existing(self):
        """Старый add_server — указать существующую папку."""
        from tkinter import simpledialog
        name = simpledialog.askstring("Новый сервер", "Имя сервера:")
        if not name:
            return
        if name in self.servers:
            Toast(self.root, "Сервер с таким именем уже есть.", "warning")
            return
        path = filedialog.askdirectory(title="Папка сервера")
        if not path:
            return
        self.servers[name] = {"path": path, "launch": None, "rcon": None}
        self.config["servers"] = self.servers
        self._save_config()
        self.server_combo.configure(values=list(self.servers.keys()))
        self.server_combo.set(name)
        self.update_server()
        Toast(self.root, f"Сервер '{name}' добавлен.", "success")