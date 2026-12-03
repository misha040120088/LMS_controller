"""Управление процессами серверов."""
from __future__ import annotations

import os
import subprocess
import threading
import time

from .events import EventBus


class ServerManager:
    def __init__(self, bus: EventBus):
        self.bus = bus
        self._processes: dict[str, subprocess.Popen] = {}
        self._start_times: dict[str, float] = {}
        self._stopping: set[str] = set()
        self._intentional_stops: set[str] = set()
        self._watchdog_enabled = False
        self._lock = threading.RLock()

    def set_watchdog(self, enabled: bool):
        self._watchdog_enabled = enabled

    def get_process(self, name: str):
        with self._lock:
            return self._processes.get(name)

    def get_start_time(self, name: str):
        with self._lock:
            return self._start_times.get(name)

    def is_running(self, name: str) -> bool:
        with self._lock:
            proc = self._processes.get(name)
            return proc is not None and proc.poll() is None

    def is_stopping(self, name: str) -> bool:
        with self._lock:
            return name in self._stopping

    def send_command(self, name: str, cmd: str) -> bool:
        with self._lock:
            proc = self._processes.get(name)
        if proc and proc.poll() is None and proc.stdin:
            try:
                proc.stdin.write(cmd + "\n")
                proc.stdin.flush()
                return True
            except Exception:
                return False
        return False

    def start(self, name: str, cwd: str, launch_cmd: list,
              watchdog_enabled: bool = False) -> tuple[bool, str | None]:
        with self._lock:
            if self.is_running(name):
                return False, "сервер уже запущен"
            if name in self._stopping:
                return False, "сервер останавливается"
            self._watchdog_enabled = watchdog_enabled
        if not launch_cmd:
            return False, "не найдена команда запуска"
        try:
            common = dict(cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", bufsize=1)
            if os.name == "nt":
                proc = subprocess.Popen(launch_cmd, **common)
            else:
                proc = subprocess.Popen(launch_cmd, start_new_session=True, **common)
            with self._lock:
                self._processes[name] = proc
                self._start_times[name] = time.time()
                self._intentional_stops.discard(name)
            threading.Thread(target=self._reader, args=(name, proc),
                             daemon=True).start()
            self.bus.emit("server_started", name)
            return True, None
        except Exception as e:
            return False, str(e)

    def _reader(self, name: str, proc: subprocess.Popen):
        try:
            for line in proc.stdout:
                self.bus.emit("server_output", name, line)
        except Exception as e:
            self.bus.emit("server_output", name, f"[чтение stdout: {e}]\n")
        finally:
            with self._lock:
                self._processes.pop(name, None)
                self._start_times.pop(name, None)
                intentional = name in self._intentional_stops
                self._intentional_stops.discard(name)
                self._stopping.discard(name)
            self.bus.emit("server_stopped", name)
            if not intentional and self._watchdog_enabled:
                self.bus.emit("server_crashed", name)

    def stop(self, name: str, timeout: int = 20) -> bool:
        with self._lock:
            proc = self._processes.get(name)
            if not proc or proc.poll() is not None:
                return False
            self._intentional_stops.add(name)
            self._stopping.add(name)
        try:
            if proc.stdin:
                try:
                    proc.stdin.write("save-all\n")
                    proc.stdin.flush()
                    time.sleep(0.3)
                except Exception:
                    pass
                proc.stdin.write("stop\n")
                proc.stdin.flush()
        except Exception:
            pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
        return True

    def stop_all(self, timeout: int = 10):
        with self._lock:
            names = [n for n, p in self._processes.items()
                     if p is not None and p.poll() is None]
        for name in names:
            self.stop(name, timeout=timeout)