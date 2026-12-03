"""Вкладка «Файлы»."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tkinter as tk
import tkinter.ttk as ttk
import zipfile
from tkinter import filedialog, messagebox, simpledialog

from ..file_manager import FileManager
from ..utils import Utils
from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, PAD, Toast


class FilesMixin:
    def _build_files_tab(self, f):
        t = self.theme
        f.rowconfigure(2, weight=1)
        f.columnconfigure(0, weight=1)

        nav = self._frame(f)
        nav.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, SPACE_SM))
        for txt, cmd in [("⬅", self._files_go_back), ("⬆", self._files_go_up),
                         ("🏠", self._files_go_root), ("↻", self.refresh_files)]:
            self._button(nav, text=txt, width=40, command=cmd
                         ).pack(side="left", padx=SPACE_XS)

        self.breadcrumbs_frame = self._frame(nav)
        self.breadcrumbs_frame.pack(side="left", fill="x", expand=True,
                                     padx=(SPACE_SM, 0))

        toolbar = self._frame(f)
        toolbar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, SPACE_SM))
        for text, cmd in [
            ("📁 Новая папка", self._new_folder),
            ("📄 Новый файл", self._new_file),
            ("✏ Переименовать", self._rename_selected),
            ("🗑 Удалить", self.delete_file),
            ("📦 Загрузить .jar", self._upload_jar),
        ]:
            color = t["danger"] if text.startswith("🗑") else None
            self._button(toolbar, text=text, command=cmd, width=130,
                         fg_color=color if color else t["panel_alt"],
                         hover_color=color if color else t["border"],
                         font=self._font).pack(side="left", padx=SPACE_XS)

        self._label(toolbar, text="Фильтр:", text_color=t["fg_muted"],
                    font=self._font).pack(side="right",
                                           padx=(SPACE_SM, SPACE_XS))
        self.file_filter_var = tk.StringVar()
        entry = self._entry(toolbar, textvariable=self.file_filter_var,
                             width=180, placeholder_text="поиск…")
        entry.pack(side="right")
        entry.bind("<KeyRelease>", lambda e: self.refresh_files())

        tree_frame = self._frame(f, fg_color=t["panel"], corner_radius=PAD)
        tree_frame.grid(row=2, column=0, columnspan=2, sticky="nsew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        columns = ("type", "size", "modified")
        self.tree = ttk.Treeview(tree_frame, columns=columns,
                                  show="tree headings", selectmode="extended",
                                  style="Files.Treeview")
        self.tree.heading("#0", text="Имя")
        self.tree.heading("type", text="Тип")
        self.tree.heading("size", text="Размер")
        self.tree.heading("modified", text="Изменено")
        self.tree.column("#0", width=340, minwidth=180)
        self.tree.column("type", width=100, anchor="center")
        self.tree.column("size", width=110, anchor="e")
        self.tree.column("modified", width=150, anchor="e")
        self.tree.grid(row=0, column=0, sticky="nsew",
                       padx=SPACE_XS, pady=SPACE_XS)
        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns", pady=SPACE_XS)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", self._on_tree_double)
        self.tree.bind("<Button-3>", self._on_tree_context)

        self.files_status = self._label(f, text="", text_color=t["fg_muted"],
                                         font=self._font)
        self.files_status.grid(row=3, column=0, columnspan=2, sticky="w",
                                pady=(SPACE_SM, 0))

    def _update_breadcrumbs(self):
        t = self.theme
        for child in self.breadcrumbs_frame.winfo_children():
            child.destroy()
        if not self._current_dir or not self.current_server_path:
            return
        try:
            rel = os.path.relpath(self._current_dir, self.current_server_path)
        except ValueError:
            rel = ""
        parts = [] if rel in ("", ".") else rel.split(os.sep)
        self._button(self.breadcrumbs_frame, text="🏠", width=36,
                     fg_color="transparent", hover_color=t["panel_alt"],
                     text_color=t["accent2"],
                     command=self._files_go_root).pack(side="left")
        accum = self.current_server_path
        for part in parts:
            accum = os.path.join(accum, part)
            self._label(self.breadcrumbs_frame, text="›",
                        text_color=t["fg_muted"]).pack(side="left", padx=2)
            self._button(self.breadcrumbs_frame, text=part,
                         fg_color="transparent", hover_color=t["panel_alt"],
                         text_color=t["accent2"],
                         command=lambda p=accum: self._files_enter(p)
                         ).pack(side="left")

    def _files_go_up(self):
        if not self._current_dir:
            return
        parent = os.path.dirname(self._current_dir)
        if parent and parent != self._current_dir:
            self._files_history.append(self._current_dir)
            self._current_dir = parent
            self.refresh_files()

    def _files_go_root(self):
        if not self.current_server_path:
            return
        self._files_history.append(self._current_dir or self.current_server_path)
        self._current_dir = self.current_server_path
        self.refresh_files()

    def _files_go_back(self):
        if self._files_history:
            self._current_dir = self._files_history.pop()
            self.refresh_files()

    def _files_enter(self, path: str):
        if os.path.isdir(path):
            self._files_history.append(self._current_dir or self.current_server_path)
            self._current_dir = path
            self.refresh_files()

    def refresh_files(self):
        if not hasattr(self, "tree"):
            return
        for i in self.tree.get_children():
            self.tree.delete(i)
        if not self.current_server_path or not os.path.isdir(self.current_server_path):
            if hasattr(self, "files_status"):
                self.files_status.configure(text="Папка сервера недоступна.")
            return
        if not self._current_dir or not os.path.isdir(self._current_dir):
            self._current_dir = self.current_server_path
        self._update_breadcrumbs()
        try:
            items = FileManager.list_dir(self._current_dir,
                                          self.file_filter_var.get().strip().lower())
            for name, is_dir, full, st in items:
                icon = "📁" if is_dir else "📄"
                self.tree.insert("", tk.END, iid=full, text=f"{icon} {name}",
                                 values=(Utils.get_file_type(full, is_dir),
                                         "-" if is_dir else Utils.format_size(st.st_size),
                                         Utils.format_time(st.st_mtime)))
            self.files_status.configure(
                text=f"Элементов: {len(items)}  ·  {self._current_dir}")
        except Exception as e:
            Toast(self.root, f"Ошибка чтения папки: {e}", "error")

    def _selected_path(self):
        if not hasattr(self, "tree"):
            return None
        sel = self.tree.selection()
        if not sel:
            return None
        iid = sel[0]
        if os.path.isabs(iid):
            return iid
        if not self._current_dir:
            return None
        return os.path.join(self._current_dir, iid)

    def _on_tree_double(self, _event):
        path = self._selected_path()
        if not path:
            return
        if os.path.isdir(path):
            self._files_enter(path)
        else:
            self._edit_selected()

    def _on_tree_context(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        path = self._selected_path()
        if not path:
            return
        menu = tk.Menu(self.root, tearoff=0)
        is_dir = os.path.isdir(path)
        if is_dir:
            menu.add_command(label="📂 Открыть",
                             command=lambda: self._files_enter(path))
        else:
            menu.add_command(label="📝 Редактировать", command=self._edit_selected)
        menu.add_separator()
        menu.add_command(label="✏ Переименовать", command=self._rename_selected)
        menu.add_command(label="🗑 Удалить", command=self.delete_file)
        if not is_dir:
            menu.add_separator()
            menu.add_command(label="💾 Сохранить как…",
                             command=lambda: self._save_as(path))
            if zipfile.is_zipfile(path):
                menu.add_command(label="🗜 Распаковать…",
                                 command=self._extract_selected)
        else:
            menu.add_separator()
            menu.add_command(label="📦 Архивировать",
                             command=self._archive_selected)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _open_path(self, path: str):
        try:
            if os.name == "nt":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
            Toast(self.root, f"Не удалось открыть: {e}", "error")

    def _edit_selected(self):
        path = self._selected_path()
        if not path or os.path.isdir(path):
            return
        self._edit_path(path)

    def _edit_path(self, path: str):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception as e:
            Toast(self.root, f"Не удалось открыть файл: {e}", "error")
            return
        t = self.theme
        win = self._toplevel(f"Редактор — {os.path.basename(path)}", "800x600")
        text = self._make_text(win, wrap="none")
        text.pack(fill="both", expand=True, padx=SPACE_SM, pady=SPACE_SM)
        text.insert("1.0", content)

        def save():
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text.get("1.0", "end-1c"))
                Toast(self.root, "Файл сохранён.", "success")
            except Exception as e:
                Toast(self.root, f"Не удалось сохранить: {e}", "error")

        self._button(win, text="💾 Сохранить", command=save,
                     fg_color=t["accent"], hover_color=t["accent_hover"],
                     font=self._font_bold).pack(pady=SPACE_SM)
        win.bind("<Escape>", lambda e: win.destroy())

    def _open_server_folder(self):
        if not self.current_server_path or not os.path.isdir(self.current_server_path):
            return
        self._files_history.clear()
        self._current_dir = self.current_server_path
        self.refresh_files()
        self._switch_tab("files")

    def _new_folder(self):
        if not self._current_dir:
            return
        name = simpledialog.askstring("Новая папка", "Имя папки:")
        if not name:
            return
        try:
            os.makedirs(os.path.join(self._current_dir, name), exist_ok=False)
            self.refresh_files()
            Toast(self.root, f"Папка '{name}' создана.", "success")
        except FileExistsError:
            Toast(self.root, f"'{name}' уже существует.", "warning")
        except Exception as e:
            Toast(self.root, f"Не удалось создать: {e}", "error")

    def _new_file(self):
        if not self._current_dir:
            return
        name = simpledialog.askstring("Новый файл", "Имя файла:")
        if not name:
            return
        path = os.path.join(self._current_dir, name)
        try:
            with open(path, "x", encoding="utf-8"):
                pass
            self.refresh_files()
            self._edit_path(path)
        except FileExistsError:
            Toast(self.root, f"'{name}' уже существует.", "warning")
        except Exception as e:
            Toast(self.root, f"Не удалось создать: {e}", "error")

    def _rename_selected(self):
        path = self._selected_path()
        if not path:
            return
        new_name = simpledialog.askstring("Переименовать", "Новое имя:",
                                          initialvalue=os.path.basename(path))
        if not new_name or new_name == os.path.basename(path):
            return
        try:
            FileManager.rename(path, new_name)
            self.refresh_files()
        except Exception as e:
            Toast(self.root, f"Не удалось переименовать: {e}", "error")

    def _save_as(self, path: str):
        base = os.path.basename(path)
        ext = os.path.splitext(base)[1]
        new_path = filedialog.asksaveasfilename(
            initialdir=os.path.dirname(path), initialfile=base,
            defaultextension=ext,
            filetypes=[("Файл", f"*{ext}"), ("Все файлы", "*.*")])
        if not new_path:
            return
        try:
            shutil.copy2(path, new_path)
            Toast(self.root, "Сохранено.", "success")
        except Exception as e:
            Toast(self.root, f"Не удалось сохранить: {e}", "error")

    def delete_file(self):
        sel = self.tree.selection() if hasattr(self, "tree") else []
        if not sel:
            Toast(self.root, "Ничего не выбрано.", "warning")
            return
        paths = [s if os.path.isabs(s) else os.path.join(self._current_dir, s)
                 for s in sel]
        if self.app_settings.get("confirm_delete", True):
            msg = (f"Удалить '{os.path.basename(paths[0])}'?" if len(paths) == 1
                   else f"Удалить {len(paths)} элементов?")
            if not messagebox.askyesno("Удаление", msg):
                return
        errors = []
        for path in paths:
            try:
                FileManager.delete(path)
            except Exception as e:
                errors.append(f"{os.path.basename(path)}: {e}")
        self.refresh_files()
        if errors:
            Toast(self.root, "Ошибки:\n" + "\n".join(errors), "error")
        else:
            Toast(self.root, f"Удалено: {len(paths)}", "success")

    def _upload_jar(self):
        if not self._current_dir:
            return
        files = filedialog.askopenfilenames(title="Выберите .jar файлы",
                                             filetypes=[("JAR", "*.jar")])
        if not files:
            return
        for src in files:
            try:
                FileManager.copy(src, self._current_dir)
            except Exception as e:
                Toast(self.root, f"Не удалось загрузить {src}: {e}", "error")
        self.refresh_files()
        Toast(self.root, f"Загружено {len(files)} файл(ов)", "success")

    def _extract_selected(self):
        path = self._selected_path()
        if not path or not zipfile.is_zipfile(path):
            Toast(self.root, "Выберите zip/jar архив.", "warning")
            return
        dest = filedialog.askdirectory(title="Куда распаковать?",
                                        initialdir=os.path.dirname(path))
        if not dest:
            return
        progress = self._make_progress("Распаковка…")
        try:
            FileManager.extract(path, dest)
            progress.destroy()
            Toast(self.root, "Распаковано.", "success")
            self.refresh_files()
        except Exception as e:
            progress.destroy()
            Toast(self.root, f"Не удалось распаковать: {e}", "error")

    def _archive_selected(self):
        path = self._selected_path()
        if not path:
            return
        base = os.path.splitext(path)[0] + ".zip"
        progress = self._make_progress("Архивация…")
        try:
            FileManager.archive(path, base)
            progress.destroy()
            Toast(self.root, f"Создано: {os.path.basename(base)}", "success")
            self.refresh_files()
        except Exception as e:
            progress.destroy()
            Toast(self.root, f"Не удалось архивировать: {e}", "error")

    def _make_progress(self, text: str):
        t = self.theme
        win = self._toplevel(text, "320x90", grab=True)
        self._label(win, text=text, font=self._font,
                    text_color=t["fg"]).pack(pady=SPACE_SM)
        pb = self._progress(win)
        pb.pack(fill="x", padx=SPACE_MD)
        pb.start()
        return win