"""Вкладка «Игроки»."""
from __future__ import annotations

import json
import os
import shutil
import tkinter as tk
import tkinter.ttk as ttk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog

from ..widgets import SPACE_XS, SPACE_SM, SPACE_MD, Toast


class PlayersMixin:
    def _build_players_tab(self, f):
        t = self.theme
        f.rowconfigure(1, weight=1)
        f.columnconfigure(0, weight=1)

        toolbar = self._frame(f)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, SPACE_SM))
        self._button(toolbar, text="🔄 Обновить", command=self.refresh_players,
                     font=self._font).pack(side="left", padx=SPACE_XS)
        self._button(toolbar, text="📂 Открыть playerdata",
                     command=self._open_playerdata, font=self._font
                     ).pack(side="left", padx=SPACE_XS)
        self._button(toolbar, text="🗑 Удалить игрока",
                     command=self._delete_player, font=self._font,
                     fg_color=t["danger"], hover_color=t["danger"]
                     ).pack(side="left", padx=SPACE_XS)

        self._label(toolbar, text="Поиск:", text_color=t["fg_muted"],
                    font=self._font).pack(side="right",
                                           padx=(SPACE_SM, SPACE_XS))
        self.players_filter_var = tk.StringVar()
        search = self._entry(toolbar, textvariable=self.players_filter_var,
                              width=220, placeholder_text="поиск…")
        search.pack(side="right")
        search.bind("<KeyRelease>", lambda e: self._filter_players())

        notebook = self._tabview(f, fg_color=t["panel"],
                                  segmented_button_fg_color=t["panel_alt"],
                                  segmented_button_selected_color=t["accent"],
                                  segmented_button_selected_hover_color=t["accent_hover"])
        notebook.grid(row=1, column=0, sticky="nsew")
        try:
            notebook._segmented_button.configure(font=self._font_bold)
        except Exception:
            pass

        tab_stats = notebook.add("Статистика")
        tab_ops = notebook.add("Операторы")
        tab_wl = notebook.add("Вайтлист")
        tab_bans = notebook.add("Баны")

        tab_stats.rowconfigure(0, weight=1)
        tab_stats.columnconfigure(0, weight=1)
        self.stats_tree = ttk.Treeview(tab_stats, columns=("value",),
                                        show="tree headings",
                                        style="Files.Treeview")
        self.stats_tree.heading("#0", text="Игрок / категория / параметр")
        self.stats_tree.heading("value", text="Значение")
        self.stats_tree.column("#0", width=560, minwidth=240)
        self.stats_tree.column("value", width=200, anchor="e")
        self.stats_tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tab_stats, orient="vertical",
                            command=self.stats_tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.stats_tree.configure(yscrollcommand=sb.set)
        self.stats_tree.bind("<Button-3>", self._on_stats_context)

        self.stats_status = self._label(tab_stats, text="",
                                         text_color=t["fg_muted"],
                                         font=self._font)
        self.stats_status.grid(row=1, column=0, columnspan=2, sticky="w",
                                pady=(SPACE_SM, 0))

        self.ops_tree = self._make_flat_tree(tab_ops)
        self.whitelist_tree = self._make_flat_tree(tab_wl)
        self.bans_tree = self._make_flat_tree(tab_bans)

        bf = self._frame(tab_ops, fg_color="transparent")
        bf.pack(pady=SPACE_XS)
        self._button(bf, text="➕ Добавить OP", command=self._add_op,
                     font=self._font).pack(side="left", padx=SPACE_XS)
        self._button(bf, text="➖ Удалить", command=self._remove_op,
                     font=self._font, fg_color=t["danger"],
                     hover_color=t["danger"]).pack(side="left", padx=SPACE_XS)

        bw = self._frame(tab_wl, fg_color="transparent")
        bw.pack(pady=SPACE_XS)
        self._button(bw, text="➕ Добавить в вайтлист",
                     command=self._add_whitelist, font=self._font
                     ).pack(side="left", padx=SPACE_XS)
        self._button(bw, text="➖ Удалить", command=self._remove_whitelist,
                     font=self._font, fg_color=t["danger"],
                     hover_color=t["danger"]).pack(side="left", padx=SPACE_XS)

        bb = self._frame(tab_bans, fg_color="transparent")
        bb.pack(pady=SPACE_XS)
        self._button(bb, text="➖ Разбанить", command=self._unban,
                     font=self._font, fg_color=t["danger"],
                     hover_color=t["danger"]).pack(side="left", padx=SPACE_XS)

    def _make_flat_tree(self, parent):
        frame = self._frame(parent, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=SPACE_XS, pady=SPACE_XS)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        t = ttk.Treeview(frame, columns=("name", "uuid", "level"),
                         show="headings", style="Files.Treeview")
        t.heading("name", text="Игрок")
        t.heading("uuid", text="UUID")
        t.heading("level", text="Уровень / Причина")
        t.column("name", width=180)
        t.column("uuid", width=320)
        t.column("level", width=180)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(frame, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        return t

    def _on_stats_context(self, event):
        row = self.stats_tree.identify_row(event.y)
        if not row:
            return
        self.stats_tree.selection_set(row)
        menu = tk.Menu(self.root, tearoff=0)
        if row.startswith("player::"):
            menu.add_command(label="📂 Открыть папку статистики",
                             command=lambda: self._open_path(
                                 self._stats_dir() or self.current_server_path))
            menu.add_command(label="📂 Открыть playerdata",
                             command=self._open_playerdata)
            menu.add_separator()
            menu.add_command(label="🗑 Удалить игрока…",
                             command=self._delete_player)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _filter_players(self):
        flt = self.players_filter_var.get().strip().lower()
        self._rebuild_stats_tree(flt)
        for tree in (self.ops_tree, self.whitelist_tree, self.bans_tree):
            self._filter_tree_flat(tree, flt)

    def _rebuild_stats_tree(self, flt: str = ""):
        if not hasattr(self, "stats_tree"):
            return
        for i in self.stats_tree.get_children(""):
            self.stats_tree.delete(i)
        raw = self._players_raw
        if not raw:
            if not flt:
                self.stats_tree.insert("", tk.END,
                                       text="— статистика не найдена —",
                                       values=("",))
                self.stats_status.configure(
                    text=f"Искал в {self.current_server_path}/<level-name>/players/stats и др."
                    if self.current_server_path else "")
            return
        tokens = flt.lower().split() if flt else []
        shown = 0
        for p in raw:
            name = p["name"]
            uuid = p["uuid"]
            categories = p["categories"]
            player_match = not tokens or self._matches(f"{name} {uuid}", tokens)
            cat_match = {}
            cat_vis = {}
            for cat_name, params in categories.items():
                cat_match[cat_name] = bool(tokens) and self._matches(cat_name, tokens)
                if not tokens or player_match or cat_match[cat_name]:
                    cat_vis[cat_name] = dict(params)
                else:
                    cat_vis[cat_name] = {
                        param: value for param, value in params.items()
                        if self._matches(f"{param} {value}", tokens)
                    }
            if tokens and not player_match and not any(cat_vis.values()):
                continue
            player_iid = f"player::{uuid}"
            self.stats_tree.insert(
                "", tk.END, iid=player_iid,
                text=f"👤 {name}  ({uuid})",
                values=(self._short_summary(categories),),
                open=bool(tokens))
            shown += 1
            for cat_name, params in sorted(categories.items()):
                vis = cat_vis[cat_name]
                if tokens and not player_match and not cat_match[cat_name] and not vis:
                    continue
                cat_iid = f"{player_iid}::cat::{cat_name}"
                cat_open = cat_match[cat_name] or (
                    bool(tokens) and not player_match and bool(vis))
                self.stats_tree.insert(
                    player_iid, tk.END, iid=cat_iid,
                    text=f"📁 {self._pretty(cat_name)}",
                    values=("",), open=cat_open)
                for param, value in sorted(vis.items()):
                    self.stats_tree.insert(
                        cat_iid, tk.END,
                        text=f"   • {self._pretty(param)}",
                        values=(self._format_stat_value(param, value),))
        if tokens:
            self.stats_status.configure(
                text=f"Найдено: {shown} из {len(raw)}  |  ПКМ по игроку → удалить/открыть папку")
        else:
            self.stats_status.configure(
                text=f"Игроков: {shown}  |  ПКМ по игроку → удалить/открыть папку")

    def _filter_tree_flat(self, tree, flt: str):
        for iid in tree.get_children(""):
            if not flt:
                tree.reattach(iid, "", tk.END)
                continue
            text = tree.item(iid, "text").lower()
            values = " ".join(str(v).lower() for v in tree.item(iid, "values"))
            if flt in text or flt in values:
                tree.reattach(iid, "", tk.END)
            else:
                tree.detach(iid)

    def _open_playerdata(self):
        if not self.current_server_path:
            return
        world_root = os.path.join(self.current_server_path, self._level_name())
        candidates = [
            os.path.join(world_root, "players"),
            os.path.join(world_root, "dimensions", "minecraft", "overworld",
                         "playerdata"),
            os.path.join(world_root, "playerdata"),
            os.path.join(self.current_server_path, "world", "playerdata"),
        ]
        for c in candidates:
            if os.path.isdir(c):
                self._open_path(c)
                return
        searched = "\n".join(candidates)
        if messagebox.askyesno(
                "Playerdata",
                f"Папка playerdata не найдена.\n\nИскал здесь:\n{searched}\n\n"
                f"Выбрать папку вручную?"):
            chosen = filedialog.askdirectory(title="Выберите папку playerdata",
                                              initialdir=self.current_server_path)
            if chosen:
                self._open_path(chosen)

    def _stats_dir(self):
        if not self.current_server_path:
            return None
        world_root = os.path.join(self.current_server_path, self._level_name())
        candidates = [
            os.path.join(world_root, "players", "stats"),
            os.path.join(world_root, "dimensions", "minecraft", "overworld", "stats"),
            os.path.join(world_root, "stats"),
            os.path.join(self.current_server_path, "world", "stats"),
        ]
        for c in candidates:
            if os.path.isdir(c):
                return c
        return None

    def refresh_players(self):
        if not self.current_server_path:
            return
        stats_dir = self._stats_dir()
        players_raw = []
        if stats_dir:
            uuid_to_name = {}
            usercache = os.path.join(self.current_server_path, "usercache.json")
            if os.path.isfile(usercache):
                try:
                    with open(usercache, "r", encoding="utf-8") as f:
                        for entry in json.load(f):
                            uuid_to_name[entry.get("uuid", "")] = entry.get("name", "?")
                except Exception:
                    pass
            for fn in sorted(os.listdir(stats_dir)):
                if not fn.endswith(".json"):
                    continue
                uuid = fn[:-5]
                name = uuid_to_name.get(uuid, uuid[:8] + "…")
                try:
                    with open(os.path.join(stats_dir, fn), "r",
                              encoding="utf-8") as f:
                        st = json.load(f)
                except Exception:
                    continue
                categories = self._normalize_stats(st)
                players_raw.append({"uuid": uuid, "name": name,
                                    "categories": categories})
        self._players_raw = players_raw
        flt = self.players_filter_var.get().strip().lower() \
            if hasattr(self, "players_filter_var") else ""
        self._rebuild_stats_tree(flt)
        self._refresh_ops_whitelist_bans()

    @staticmethod
    def _matches(text: str, tokens: list) -> bool:
        if not tokens:
            return True
        t = text.lower()
        return all(tok in t for tok in tokens)

    @staticmethod
    def _normalize_stats(st: dict) -> dict:
        if "stats" in st and isinstance(st["stats"], dict):
            out = {}
            for cat, params in st["stats"].items():
                if not isinstance(params, dict):
                    continue
                cat_clean = cat.replace("minecraft:", "")
                out[cat_clean] = {p.replace("minecraft:", ""): v
                                  for p, v in params.items()}
            return out
        out = {}
        for cat, params in st.items():
            if isinstance(params, dict):
                out[cat.replace("minecraft:", "")] = {
                    p.replace("minecraft:", ""): v for p, v in params.items()}
            elif isinstance(params, (int, float)):
                out.setdefault("custom", {})[cat.replace("minecraft:", "")] = params
        return out

    @staticmethod
    def _pretty(key: str) -> str:
        return (key.replace("minecraft:", "")
                   .replace("_", " ")
                   .replace(".", " · ")
                   .title())

    @staticmethod
    def _format_stat_value(param: str, value) -> str:
        if isinstance(value, float):
            return f"{value:,.2f}".replace(",", " ")
        if isinstance(value, int):
            if "time" in param.lower() or "play" in param.lower():
                hours = value / 20 / 3600
                return f"{value:,}".replace(",", " ") + f"  ({hours:.1f} ч)"
            return f"{value:,}".replace(",", " ")
        if isinstance(value, dict):
            return f"({len(value)} записей)"
        return str(value)

    @staticmethod
    def _short_summary(categories: dict) -> str:
        custom = categories.get("custom", {})
        play = custom.get("play_time") or custom.get("play_one_minute") or 0
        hours = play / 20 / 3600 if play else 0
        deaths = custom.get("deaths") or 0
        return f"{hours:.1f} ч · смертей: {deaths}"

    def _refresh_ops_whitelist_bans(self):
        if not self.current_server_path:
            return
        for tree, fname, fields in [
            (self.ops_tree, "ops.json",
             lambda e: (e.get("name", "?"), e.get("uuid", ""), e.get("level", 4))),
            (self.whitelist_tree, "whitelist.json",
             lambda e: (e.get("name", "?"), e.get("uuid", ""), "—")),
            (self.bans_tree, "banned-players.json",
             lambda e: (e.get("name", "?"), e.get("uuid", ""), e.get("reason", ""))),
        ]:
            for i in tree.get_children():
                tree.delete(i)
            path = os.path.join(self.current_server_path, fname)
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        for e in json.load(f):
                            tree.insert("", tk.END, values=fields(e))
                except Exception:
                    pass

    def _delete_player(self):
        if not hasattr(self, "stats_tree"):
            return
        sel = self.stats_tree.selection()
        if not sel:
            Toast(self.root, "Выберите игрока в дереве статистики.", "warning")
            return
        iid = sel[0]
        if "::cat::" in iid:
            iid = iid.split("::cat::")[0]
        if not iid.startswith("player::"):
            Toast(self.root, "Выберите именно игрока (верхний уровень).", "warning")
            return
        uuid = iid.split("::", 1)[1]
        node_text = self.stats_tree.item(iid, "text")
        name = node_text.split("(")[0].replace("👤", "").strip()

        if not messagebox.askyesno(
                "Удаление игрока",
                f"Удалить ВСЕ данные игрока?\n\n"
                f"Имя: {name}\nUUID: {uuid}\n\n"
                f"Будут удалены:\n"
                f"• статистика\n• playerdata (.dat)\n• достижения\n"
                f"• записи в ops / whitelist / banned-players\n\n"
                f"Действие необратимо."):
            return
        make_backup = messagebox.askyesno("Резервная копия",
                                            "Создать бэкап удаляемых файлов?")
        world_root = os.path.join(self.current_server_path, self._level_name())
        paths = []
        sd = self._stats_dir()
        if sd:
            paths.append(os.path.join(sd, f"{uuid}.json"))
        for candidate in [
            os.path.join(world_root, "players", f"{uuid}.dat"),
            os.path.join(world_root, "dimensions", "minecraft", "overworld",
                         "playerdata", f"{uuid}.dat"),
            os.path.join(world_root, "playerdata", f"{uuid}.dat"),
            os.path.join(world_root, "advancements", f"{uuid}.json"),
            os.path.join(world_root, "dimensions", "minecraft", "overworld",
                         "advancements", f"{uuid}.json"),
            os.path.join(world_root, "players", "advancements", f"{uuid}.json"),
        ]:
            if os.path.isfile(candidate):
                paths.append(candidate)
        if make_backup and paths:
            try:
                backup_dir = os.path.join(
                    self.current_server_path, "backups",
                    f"player_delete_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
                os.makedirs(backup_dir, exist_ok=True)
                for p in paths:
                    shutil.copy2(p, os.path.join(backup_dir, os.path.basename(p)))
            except Exception as e:
                Toast(self.root, f"Не удалось создать бэкап: {e}", "error")
                return
        removed = 0
        errors = []
        for p in paths:
            try:
                os.remove(p)
                removed += 1
            except Exception as e:
                errors.append(f"{p}: {e}")
        for f in ("usercache.json", "ops.json", "whitelist.json",
                  "banned-players.json"):
            removed += self._remove_from_json(
                os.path.join(self.current_server_path, f), uuid)
        if errors:
            Toast(self.root, f"Удалено: {removed}. Ошибки: {len(errors)}", "warning")
        else:
            Toast(self.root, f"Игрок {name} удалён (файлов: {removed}).", "success")
        self.refresh_players()

    @staticmethod
    def _remove_from_json(path: str, uuid: str, key: str = "uuid") -> int:
        if not os.path.isfile(path):
            return 0
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                return 0
            before = len(data)
            data = [e for e in data
                    if str(e.get(key, "")).replace("-", "") != uuid.replace("-", "")]
            if len(data) != before:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                return before - len(data)
        except Exception:
            pass
        return 0

    def _add_op(self):
        name = simpledialog.askstring("Добавить OP", "Имя игрока:")
        if name:
            self._rcon_or_msg(f"op {name}")

    def _remove_op(self):
        sel = self.ops_tree.selection()
        if sel:
            name = self.ops_tree.item(sel[0])["values"][0]
            self._rcon_or_msg(f"deop {name}")

    def _add_whitelist(self):
        name = simpledialog.askstring("Вайтлист", "Имя игрока:")
        if name:
            self._rcon_or_msg(f"whitelist add {name}")

    def _remove_whitelist(self):
        sel = self.whitelist_tree.selection()
        if sel:
            name = self.whitelist_tree.item(sel[0])["values"][0]
            self._rcon_or_msg(f"whitelist remove {name}")

    def _unban(self):
        sel = self.bans_tree.selection()
        if sel:
            name = self.bans_tree.item(sel[0])["values"][0]
            self._rcon_or_msg(f"pardon {name}")

    def _rcon_or_msg(self, cmd):
        rcon = self._get_rcon()
        if rcon is not None and rcon.available:
            def on_done(resp):
                self._schedule_ui(lambda: Toast(self.root, f"RCON: {resp}", "success"))
                self._schedule_ui(self.refresh_players)
            def on_err(e):
                self._schedule_ui(lambda: Toast(self.root, f"RCON: {e}", "error"))
            rcon.command_async(cmd, on_done, on_err)
            return
        self._send_macro(cmd)
        Toast(self.root, f"Отправлено в консоль: {cmd}", "info")