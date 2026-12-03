"""Конфигурация: пути, дефолты, темы, загрузка/сохранение."""
from __future__ import annotations

import json
import os
import sys

# ---------- пути ----------

def _appdata_dir() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    path = os.path.join(base, "LMS Controller")
    os.makedirs(path, exist_ok=True)
    return path


SCRIPT_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
DATA_DIR = _appdata_dir()
CONFIG_PATH = os.path.join(DATA_DIR, "SC_config.json")
LOG_PATH = os.path.join(DATA_DIR, "controller.log")

# ---------- дефолтный конфиг ----------

DEFAULT_CONFIG = {
    "servers": {},
    "optional_val": {
        "difficulty": ["peaceful", "easy", "normal", "hard"],
        "gamemode": ["survival", "creative", "adventure", "spectator"],
        "level-type": ["default", "flat", "largeBiomes", "amplified", "buffet"],
        **{k: ["true", "false"] for k in [
            "allow-flight", "allow-nether", "broadcast-console-to-ops",
            "broadcast-rcon-to-ops", "enable-command-block",
            "enable-jmx-monitoring", "enable-query", "enable-rcon",
            "enable-status", "enforce-secure-profile", "enforce-whitelist",
            "force-gamemode", "generate-structures", "hardcore",
            "hide-online-players", "online-mode", "prevent-proxy-connections",
            "pvp", "require-resource-pack", "spawn-animals",
            "spawn-monsters", "spawn-npcs", "sync-chunk-writes",
            "use-native-transport", "white-list",
        ]},
    },
    "rcon": {"host": "127.0.0.1", "port": 25575, "password": ""},
    "app": {
        "theme": "dark",
        "font_family": "Segoe UI",
        "font_size": 12,
        "confirm_delete": True,
        "auto_backup_properties": True,
        "watchdog": False,
        "auto_start": False,
    },
}


# ---------- темы ----------

THEMES = {
    "dark": {
        "bg": "#0d1117", "panel": "#161b22", "panel_alt": "#21262d",
        "border": "#30363d", "fg": "#e6edf3", "fg_muted": "#8b949e",
        "accent": "#2f81f7", "accent_hover": "#1f6feb", "accent2": "#58a6ff",
        "success": "#3fb950", "warning": "#d29922", "danger": "#f85149",
        "error": "#f85149", "entry_bg": "#0d1117", "entry_fg": "#e6edf3",
        "select_bg": "#1f6feb", "select_fg": "#ffffff",
        "tree_bg": "#0d1117", "tree_fg": "#e6edf3",
        "tree_sel_bg": "#1f6feb", "tree_sel_fg": "#ffffff",
    },
    "light": {
        "bg": "#ffffff", "panel": "#f6f8fa", "panel_alt": "#eaeef2",
        "border": "#d0d7de", "fg": "#1f2328", "fg_muted": "#656d76",
        "accent": "#0969da", "accent_hover": "#0550ae", "accent2": "#218bff",
        "success": "#1a7f37", "warning": "#9a6700", "danger": "#cf222e",
        "error": "#cf222e", "entry_bg": "#ffffff", "entry_fg": "#1f2328",
        "select_bg": "#0969da", "select_fg": "#ffffff",
        "tree_bg": "#ffffff", "tree_fg": "#1f2328",
        "tree_sel_bg": "#0969da", "tree_sel_fg": "#ffffff",
    },
    "nord": {
        "bg": "#2e3440", "panel": "#3b4252", "panel_alt": "#434c5e",
        "border": "#4c566a", "fg": "#eceff4", "fg_muted": "#d8dee9",
        "accent": "#88c0d0", "accent_hover": "#81a1c1", "accent2": "#8fbcbb",
        "success": "#a3be8c", "warning": "#ebcb8b", "danger": "#bf616a",
        "error": "#bf616a", "entry_bg": "#242933", "entry_fg": "#eceff4",
        "select_bg": "#5e81ac", "select_fg": "#eceff4",
        "tree_bg": "#242933", "tree_fg": "#eceff4",
        "tree_sel_bg": "#5e81ac", "tree_sel_fg": "#eceff4",
    },
    "minecraft": {
        "bg": "#2b2b2b", "panel": "#3b3b3b", "panel_alt": "#454545",
        "border": "#5a5a5a", "fg": "#f0f0f0", "fg_muted": "#bdbdbd",
        "accent": "#7cb342", "accent_hover": "#689f38", "accent2": "#8d6e63",
        "success": "#7cb342", "warning": "#fbc02d", "danger": "#c62828",
        "error": "#e53935", "entry_bg": "#1f1f1f", "entry_fg": "#ffffff",
        "select_bg": "#5d7d3a", "select_fg": "#ffffff",
        "tree_bg": "#1f1f1f", "tree_fg": "#f0f0f0",
        "tree_sel_bg": "#5d7d3a", "tree_sel_fg": "#ffffff",
    },
}


# ---------- миграция ----------

def migrate_servers(data: dict) -> dict:
    """Старый формат servers[name] = 'path' → dict."""
    servers = data.get("servers", {})
    for name in list(servers.keys()):
        val = servers[name]
        if isinstance(val, str):
            servers[name] = {"path": val, "launch": None, "rcon": None}
        elif isinstance(val, dict):
            val.setdefault("path", "")
            val.setdefault("launch", None)
            val.setdefault("rcon", None)
    data["servers"] = servers
    return data


def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            for key, val in DEFAULT_CONFIG.items():
                if key not in data:
                    data[key] = json.loads(json.dumps(val))
            for section in ("app", "rcon"):
                if not isinstance(data.get(section), dict):
                    data[section] = {}
                for k, v in DEFAULT_CONFIG[section].items():
                    data[section].setdefault(k, v)
            return migrate_servers(data)
        except (json.JSONDecodeError, OSError):
            pass
    data = json.loads(json.dumps(DEFAULT_CONFIG))
    save_config(data)
    return data


def save_config(data: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, sort_keys=True, indent=2, ensure_ascii=False)
    except OSError:
        pass