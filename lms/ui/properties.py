"""Вкладка «Свойства server.properties»."""
from __future__ import annotations

import os
import shutil
import tkinter as tk
import tkinter.ttk as ttk

from ..utils import Utils
from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, Toast


class PropertiesMixin:
    def _build_properties_tab(self, f):
        t = self.theme
        f.rowconfigure(2, weight=1)
        f.columnconfigure(0, weight=1)

        toolbar = self._frame(f)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, SPACE_SM))
        self._button(toolbar, text="📥 Загрузить", command=self.load_properties,
                     font=self._font).pack(side="left", padx=SPACE_XS)
        self._button(toolbar, text="💾 Сохранить", command=self.save_properties,
                     fg_color=t["accent"], hover_color=t["accent_hover"],
                     font=self._font_bold).pack(side="left", padx=SPACE_XS)
        self._button(toolbar, text="↩ Отменить", command=self.load_properties,
                     font=self._font).pack(side="left", padx=SPACE_XS)
        self._label(toolbar, text="Поиск:", text_color=t["fg_muted"],
                    font=self._font).pack(side="right",
                                           padx=(SPACE_SM, SPACE_XS))
        self.props_search_var = tk.StringVar()
        search_entry = self._entry(toolbar, textvariable=self.props_search_var,
                                    width=220, placeholder_text="поиск…")
        search_entry.pack(side="right")
        search_entry.bind("<KeyRelease>",
                          lambda e: self._rebuild_props_grid(
                              self.props_search_var.get().strip().lower()))

        self.props_modified_label = self._label(f, text="",
                                                 text_color=t["warning"],
                                                 font=self._font)
        self.props_modified_label.grid(row=1, column=0, sticky="w")

        canvas = tk.Canvas(f, highlightthickness=0, bg=t["bg"], bd=0)
        canvas.grid(row=2, column=0, sticky="nsew")
        sb = ttk.Scrollbar(f, orient="vertical", command=canvas.yview)
        sb.grid(row=2, column=1, sticky="ns")
        canvas.configure(yscrollcommand=sb.set)

        self.props_inner = self._frame(canvas)
        canvas.create_window((0, 0), window=self.props_inner, anchor="nw")
        self.props_inner.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        def _on_wheel(e):
            try:
                if canvas.winfo_containing(e.x_root, e.y_root) is not None:
                    canvas.yview_scroll(int(-e.delta / 120), "units")
            except Exception:
                pass
        canvas.bind_all("<MouseWheel>", _on_wheel, add="+")
        self._props_canvas = canvas

    def _render_property_row(self, row: int, key: str, value: str):
        t = self.theme
        label = self._label(self.props_inner,
                             text=key.replace("_", " ").title(),
                             anchor="w", width=280, font=self._font,
                             text_color=t["fg"])
        label.grid(row=row, column=0, sticky="w",
                   padx=(SPACE_XS, SPACE_SM), pady=2)
        if key in self.optional_values:
            var = tk.StringVar(value=value)
            widget = self._option_menu(self.props_inner, variable=var,
                                        values=self.optional_values[key],
                                        font=self._font)
            widget.grid(row=row, column=1, sticky="ew",
                        padx=(0, SPACE_SM), pady=2)
            widget.configure(command=lambda _v, k=key: self._refresh_modified_label())
            self.properties_widgets[key] = {"type": "combo", "var": var,
                                             "widget": widget, "label": label}
        else:
            var = tk.StringVar(value=value)
            widget = self._entry(self.props_inner, textvariable=var,
                                  font=self._font)
            widget.grid(row=row, column=1, sticky="ew",
                        padx=(0, SPACE_SM), pady=2)
            var.trace_add("write", lambda *_, k=key: self._refresh_modified_label())
            self.properties_widgets[key] = {"type": "entry", "var": var,
                                             "widget": widget, "label": label}
        self.props_inner.columnconfigure(1, weight=1)

    def _refresh_modified_label(self):
        if not hasattr(self, "props_modified_label"):
            return
        changed = [k for k, w in self.properties_widgets.items()
                   if w["var"].get() != self._properties_loaded_from_file.get(k)]
        self.props_modified_label.configure(
            text=f"Изменено: {len(changed)}" if changed else "")

    def _rebuild_props_grid(self, flt: str = ""):
        current = {k: w["var"].get() for k, w in self.properties_widgets.items()}
        for child in self.props_inner.winfo_children():
            child.destroy()
        self.properties_widgets.clear()
        row = 0
        for key, original in self._properties_loaded_from_file.items():
            value = current.get(key, original)
            if flt and flt not in key.lower() and flt not in value.lower():
                continue
            self._render_property_row(row, key, value)
            row += 1
        self.props_inner.columnconfigure(1, weight=1)
        self._refresh_modified_label()

    def load_properties(self):
        if not self.current_server_path:
            return
        path = os.path.join(self.current_server_path, "server.properties")
        if not os.path.isfile(path):
            Toast(self.root, "server.properties не найден.", "error")
            return
        try:
            for child in self.props_inner.winfo_children():
                child.destroy()
            self.properties_widgets.clear()
            self._properties_loaded_from_file.clear()
            pairs = Utils.parse_properties(path)
            row = 0
            for kind, key, value in pairs:
                if kind != "kv":
                    continue
                self._render_property_row(row, key, value)
                self._properties_loaded_from_file[key] = value
                row += 1
            self.props_inner.columnconfigure(1, weight=1)
            self._refresh_modified_label()
            self._level_name_cache = None
        except Exception as e:
            Toast(self.root, f"Не удалось загрузить свойства: {e}", "error")

    def save_properties(self):
        if not self.current_server_path:
            return
        path = os.path.join(self.current_server_path, "server.properties")
        if not os.path.isfile(path):
            Toast(self.root, "server.properties не найден.", "error")
            return
        try:
            if self.app_settings.get("auto_backup_properties", True):
                shutil.copy2(path, path + ".backup")
            pairs = Utils.parse_properties(path)
            updated = {k: w["var"].get() for k, w in self.properties_widgets.items()}
            Utils.write_properties(path, pairs, updated)
            self._properties_loaded_from_file = dict(updated)
            self._refresh_modified_label()
            self._level_name_cache = None
            Toast(self.root, "Свойства сохранены.", "success")
        except Exception as e:
            Toast(self.root, f"Не удалось сохранить: {e}", "error")