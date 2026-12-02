"""Analiz raporlarının oturum bazlı, kısa ömürlü sunucu deposu.

Anahtar: (user_id, session_id). Başka oturum okuyamaz.
"""

import time
import threading

_TTL = 2 * 60 * 60
_lock = threading.Lock()
_store: dict[tuple[str, str], dict] = {}


def save(user_id: str, session_id: str, record: dict) -> None:
    with _lock:
        _store[(user_id, session_id)] = {"data": record, "expires_at": time.time() + _TTL}


def get(user_id: str, session_id: str) -> dict | None:
    with _lock:
        item = _store.get((user_id, session_id))
        if not item:
            return None
        if item["expires_at"] < time.time():
            _store.pop((user_id, session_id), None)
            return None
        return item["data"]


def clear() -> None:
    with _lock:
        _store.clear()
