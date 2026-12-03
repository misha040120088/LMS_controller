"""RCON-клиент с блокировкой."""
from __future__ import annotations

import threading

try:
    from mcrcon import MCRcon
except ImportError:
    MCRcon = None


class RconClient:
    def __init__(self, host: str, port: int, password: str):
        self.host = host
        self.port = int(port)
        self.password = password
        self._lock = threading.Lock()
        self._available = MCRcon is not None and bool(password)

    @property
    def available(self) -> bool:
        return self._available

    def command(self, cmd: str, timeout: int = 2) -> str:
        if not self._available:
            raise RuntimeError("RCON не настроен (pip install mcrcon + пароль)")
        with self._lock:
            with MCRcon(self.host, self.password,
                        port=self.port, timeout=timeout) as mcr:
                return mcr.command(cmd)

    def command_async(self, cmd: str, on_done, on_error=None, timeout: int = 2):
        def worker():
            try:
                resp = self.command(cmd, timeout=timeout)
                on_done(resp)
            except Exception as e:
                if on_error:
                    on_error(e)
        threading.Thread(target=worker, daemon=True).start()