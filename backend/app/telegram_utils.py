"""Telegram Bot API yardımcıları.

Token yalnızca backend ortam değişkeninden okunur; log/hata çıktılarında
maskelenir. Gerçek token hiçbir yerde döndürülmez.
"""

import os

import requests

from .redact import redact

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

_BASE = "https://api.telegram.org/bot{token}/{method}"


def is_configured() -> bool:
    return bool(TELEGRAM_TOKEN)


def get_bot_info() -> dict:
    """getMe — bot bilgilerini döndürür (token içermez)."""
    if not TELEGRAM_TOKEN:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN ayarlanmamış"}
    try:
        r = requests.get(_BASE.format(token=TELEGRAM_TOKEN, method="getMe"), timeout=10)
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.ok and data.get("ok"):
            result = data.get("result", {}) or {}
            return {
                "ok": True,
                "status": r.status_code,
                "id": result.get("id"),
                "username": result.get("username"),
                "first_name": result.get("first_name"),
            }
        return {
            "ok": False,
            "status": r.status_code,
            "error": redact(data.get("description") or "getMe başarısız"),
        }
    except Exception as e:
        return {"ok": False, "error": redact(e)}


def send_to_telegram(chat_id: str, text: str, parse_mode: str | None = "Markdown") -> dict:
    if not TELEGRAM_TOKEN:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN ayarlanmamış"}
    if not chat_id:
        return {"ok": False, "error": "chat_id gerekli"}
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    try:
        r = requests.post(
            _BASE.format(token=TELEGRAM_TOKEN, method="sendMessage"),
            json=payload,
            timeout=10,
        )
        try:
            data = r.json()
        except ValueError:
            data = {}
        if not r.ok or not data.get("ok"):
            return {
                "ok": False,
                "status": r.status_code,
                "error": redact(data.get("description") or "sendMessage başarısız"),
            }
        result = data.get("result", {}) or {}
        return {"ok": True, "status": r.status_code, "message_id": result.get("message_id")}
    except Exception as e:
        return {"ok": False, "error": redact(e)}
