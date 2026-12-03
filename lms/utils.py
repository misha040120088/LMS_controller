"""Утилиты: форматирование, properties, определение команды запуска."""
from __future__ import annotations

import glob
import os
from datetime import datetime

from .config import LOG_PATH


def detect_launch_command(path: str) -> list[str] | None:
    if not path or not os.path.isdir(path):
        return None
    for script in ("run.bat", "run.sh"):
        p = os.path.join(path, script)
        if os.path.isfile(p):
            return ["cmd", "/c", p] if os.name == "nt" else ["bash", p]
    jar = os.path.join(path, "server.jar")
    if os.path.isfile(jar):
        return ["java", "-Xmx2G", "-Xms1G", "-jar", "server.jar", "nogui"]
    for pattern in ("forge-*.jar", "fabric-server-launch.jar"):
        matches = glob.glob(os.path.join(path, pattern))
        if matches:
            return ["java", "-Xmx2G", "-jar", matches[0], "nogui"]
    return None


class Utils:
    @staticmethod
    def get_file_type(path: str, is_dir: bool = False) -> str:
        if is_dir:
            return "Папка"
        ext = os.path.splitext(path)[1].lower()
        return {
            ".properties": "Properties", ".json": "JSON", ".jar": "JAR",
            ".bat": "Batch", ".sh": "Shell", ".txt": "Текст",
            ".log": "Лог", ".zip": "ZIP", ".yml": "YAML", ".toml": "TOML",
            ".png": "PNG", ".dat": "Data", ".mca": "Region",
        }.get(ext, "Файл")

    @staticmethod
    def format_size(size: float) -> str:
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} PB"

    @staticmethod
    def format_time(ts: float) -> str:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")

    @staticmethod
    def format_uptime(seconds: float) -> str:
        seconds = int(seconds)
        h, r = divmod(seconds, 3600)
        m, s = divmod(r, 60)
        if h:
            return f"{h}ч {m:02d}м"
        if m:
            return f"{m}м {s:02d}с"
        return f"{s}с"

    @staticmethod
    def parse_properties(path: str) -> list:
        result = []
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                raw = line.rstrip("\n")
                stripped = raw.strip()
                if not stripped:
                    result.append(("blank", "", ""))
                elif stripped.startswith("#"):
                    result.append(("comment", "", raw))
                elif "=" in stripped:
                    k, v = stripped.split("=", 1)
                    result.append(("kv", k.strip(), v.strip()))
                else:
                    result.append(("comment", "", raw))
        return result

    @staticmethod
    def write_properties(path: str, lines: list, updated: dict) -> None:
        written = set()
        out = []
        for kind, key, value in lines:
            if kind == "kv" and key in updated:
                val = updated[key]
                if val != "":
                    out.append(f"{key}={val}\n")
                    written.add(key)
            elif kind == "kv":
                out.append(f"{key}={value}\n")
                written.add(key)
            elif kind == "comment":
                out.append(value + "\n")
            else:
                out.append("\n")
        for key, value in updated.items():
            if key not in written and value != "":
                out.append(f"{key}={value}\n")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(out)

    @staticmethod
    def log_action(msg: str):
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
        except OSError:
            pass