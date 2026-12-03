"""Вкладка «Моды»."""
from __future__ import annotations

import os
import tkinter as tk
import tkinter.ttk as ttk
from tkinter import messagebox

from ..utils import Utils
from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, PAD, Toast


class ModsMixin:
    def _build_mods_tab(self, f):
        t = self.theme
        f.rowconfigure(1, weight=1)
        f.columnconfigure(0, weight=1)

        toolbar = self._frame(f)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, SPACE_SM))
        for text, cmd in [
            ("🔄 Обновить", self.refresh_mods),
            ("✅ Включить", self._enable_mods),
            ("🚫 Отключить", self._disable_mods),
            ("🗑 Удалить", self._delete_mods),
            ("📂 Открыть папку", self._open_mods_folder),
        ]:
            color = t["danger"] if text.startswith("🗑") else None
            self._button(toolbar, text=text, command=cmd, font=self._font,
                         fg_color=color if color else t["panel_alt"],
                         hover_color=color if color else t["border"]
                         ).pack(side="left", padx=SPACE_XS)

        tree_frame = self._frame(f, fg_color=t["panel"], corner_radius=PAD)
        tree_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        cols = ("mod", "status", "size", "modified")
        self.mods_tree = ttk.Treeview(tree_frame, columns=cols, show="headings",
                                       selectmode="extended",
                                       style="Files.Treeview")
        self.mods_tree.heading("mod", text="Мод")
        self.mods_tree.heading("status", text="Статус")
        self.mods_tree.heading("size", text="Размер")
        self.mods_tree.heading("modified", text="Изменено")
        self.mods_tree.column("mod", width=420, anchor="w")
        self.mods_tree.column("status", width=110, anchor="center")
        self.mods_tree.column("size", width=110, anchor="e")
        self.mods_tree.column("modified", width=150, anchor="e")
        self.mods_tree.grid(row=0, column=0, sticky="nsew",
                            padx=SPACE_XS, pady=SPACE_XS)
        sb = ttk.Scrollbar(tree_frame, orient="vertical",
                            command=self.mods_tree.yview)
        sb.grid(row=0, column=1, sticky="ns", pady=SPACE_XS)
        self.mods_tree.configure(yscrollcommand=sb.set)
        self.mods_tree.bind("<Double-1>", lambda e: self._toggle_selected_mods())

        self.mods_status = self._label(f, text="", text_color=t["fg_muted"],
                                        font=self._font)
        self.mods_status.grid(row=2, column=0, columnspan=2, sticky="w",
                               pady=(SPACE_SM, 0))

    def _mods_dir(self):
        if not self.current_server_path:
            return None
        d = os.path.join(self.current_server_path, "mods")
        return d if os.path.isdir(d) else None

    def refresh_mods(self):
        if not hasattr(self, "mods_tree"):
            return
        for i in self.mods_tree.get_children():
            self.mods_tree.delete(i)
        d = self._mods_dir()
        if not d:
            self.mods_status.configure(text="Папка mods не найдена.")
            return
        count = 0
        try:
            for name in sorted(os.listdir(d), key=str.lower):
                full = os.path.join(d, name)
                if not os.path.isfile(full):
                    continue
                st = os.stat(full)
                if name.endswith(".disabled"):
                    status = "🚫 отключён"
                elif name.endswith(".jar"):
                    status = "✅ включён"
                else:
                    status = "—"
                self.mods_tree.insert("", tk.END, iid=full, values=(
                    name, status, Utils.format_size(st.st_size),
                    Utils.format_time(st.st_mtime)))
                count += 1
            self.mods_status.configure(text=f"Модов: {count}")
        except Exception as e:
            Toast(self.root, f"Ошибка чтения модов: {e}", "error")

    def _selected_mods(self):
        d = self._mods_dir()
        if not d:
            return []
        return [iid if os.path.isabs(iid) else os.path.join(d, iid)
                for iid in self.mods_tree.selection()]

    def _toggle_selected_mods(self):
        for path in self._selected_mods():
            try:
                if path.endswith(".jar"):
                    os.rename(path, path + ".disabled")
                elif path.endswith(".jar.disabled"):
                    os.rename(path, path[:-len(".disabled")])
            except Exception as e:
                Toast(self.root, f"Не удалось переключить: {e}", "error")
        self.refresh_mods()

    def _enable_mods(self):
        for path in self._selected_mods():
            if path.endswith(".disabled"):
                try:
                    os.rename(path, path[:-len(".disabled")])
                except Exception as e:
                    Toast(self.root, f"Не удалось включить: {e}", "error")
        self.refresh_mods()

    def _disable_mods(self):
        for path in self._selected_mods():
            if path.endswith(".jar"):
                try:
                    os.rename(path, path + ".disabled")
                except Exception as e:
                    Toast(self.root, f"Не удалось отключить: {e}", "error")
        self.refresh_mods()

    def _delete_mods(self):
        paths = self._selected_mods()
        if not paths:
            return
        if not messagebox.askyesno("Удаление", f"Удалить {len(paths)} мод(ов)?"):
            return
        for path in paths:
            try:
                os.remove(path)
            except Exception as e:
                Toast(self.root, f"Не удалось удалить: {e}", "error")
        self.refresh_mods()

    def _open_mods_folder(self):
        d = self._mods_dir()
        if d:
            self._open_path(d)