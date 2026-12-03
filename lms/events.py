"""Простая шина событий."""
from __future__ import annotations

import threading

from .utils import Utils


class EventBus:
    def __init__(self):
        self._subs: dict[str, list] = {}
        self._lock = threading.Lock()

    def on(self, event: str, handler):
        with self._lock:
            self._subs.setdefault(event, []).append(handler)

    def off(self, event: str, handler):
        with self._lock:
            try:
                self._subs.get(event, []).remove(handler)
            except ValueError:
                pass

    def emit(self, event: str, *args, **kwargs):
        with self._lock:
            handlers = list(self._subs.get(event, []))
        for h in handlers:
            try:
                h(*args, **kwargs)
            except Exception as e:
                Utils.log_action(f"Event '{event}' handler error: {e}")