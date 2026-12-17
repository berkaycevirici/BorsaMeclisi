"""Telegram entegrasyonu mock testleri (ağ yok) + endpoint davranışı."""

import atexit
import os
import pathlib

# Gerçek borsa.db'ye dokunmamak için geçici veritabanı
DB_FILE = "test_telegram.db"
os.environ["DATABASE_URL"] = f"sqlite:///./{DB_FILE}"
atexit.register(lambda: pathlib.Path(DB_FILE).unlink(missing_ok=True))

from fastapi.testclient import TestClient  # noqa: E402

from app import telegram_utils as tg
from app.main import app
from app.redact import redact


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.ok = status < 400

    def json(self):
        return self._payload


def test_send_success_payload():
    captured = {}
    orig_post, orig_token = tg.requests.post, tg.TELEGRAM_TOKEN
    tg.TELEGRAM_TOKEN = "123456789:" + "A" * 35

    def fake_post(url, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        return FakeResp({"ok": True, "result": {"message_id": 42}})

    tg.requests.post = fake_post
    try:
        res = tg.send_to_telegram("111", "merhaba")
    finally:
        tg.requests.post, tg.TELEGRAM_TOKEN = orig_post, orig_token

    assert res["ok"] is True and res["message_id"] == 42
    assert captured["json"]["chat_id"] == "111"
    assert captured["json"]["text"] == "merhaba"
    assert "sendMessage" in captured["url"]
    print("PASS telegram_send_success")


def test_send_api_error_redacted():
    orig_post, orig_token = tg.requests.post, tg.TELEGRAM_TOKEN
    tg.TELEGRAM_TOKEN = "123456789:" + "B" * 35
    tg.requests.post = lambda *a, **k: FakeResp(
        {"ok": False, "description": "Bad Request: chat not found"}, status=400)
    try:
        res = tg.send_to_telegram("999", "x")
    finally:
        tg.requests.post, tg.TELEGRAM_TOKEN = orig_post, orig_token

    assert res["ok"] is False and res["status"] == 400
    assert "chat not found" in res["error"]
    assert "123456789:" not in str(res)
    print("PASS telegram_send_api_error")


def test_missing_config():
    orig_token = tg.TELEGRAM_TOKEN
    tg.TELEGRAM_TOKEN = ""
    try:
        assert tg.send_to_telegram("1", "x")["ok"] is False
        assert tg.get_bot_info()["ok"] is False
    finally:
        tg.TELEGRAM_TOKEN = orig_token
    orig_token2 = tg.TELEGRAM_TOKEN
    tg.TELEGRAM_TOKEN = "123456789:" + "C" * 35
    try:
        assert tg.send_to_telegram("", "x")["ok"] is False
    finally:
        tg.TELEGRAM_TOKEN = orig_token2
    print("PASS telegram_missing_config")


def test_getme_success_and_error():
    orig_get, orig_token = tg.requests.get, tg.TELEGRAM_TOKEN
    tg.TELEGRAM_TOKEN = "123456789:" + "D" * 35
    tg.requests.get = lambda *a, **k: FakeResp(
        {"ok": True, "result": {"id": 8014380159, "username": "test_bot", "first_name": "T"}})
    try:
        info = tg.get_bot_info()
    finally:
        tg.requests.get, tg.TELEGRAM_TOKEN = orig_get, orig_token
    assert info["ok"] is True and info["username"] == "test_bot"
    assert "token" not in info

    tg.TELEGRAM_TOKEN = "123456789:" + "E" * 35
    tg.requests.get = lambda *a, **k: FakeResp({"ok": False, "description": "Unauthorized"}, status=401)
    try:
        err = tg.get_bot_info()
    finally:
        tg.requests.get, tg.TELEGRAM_TOKEN = orig_get, orig_token
    assert err["ok"] is False and err["status"] == 401
    print("PASS telegram_getme")


def test_redact_telegram_token():
    token = "123456789:" + "F" * 35
    safe = redact(f"url https://api.telegram.org/bot{token}/sendMessage hata")
    assert token not in safe
    assert "123456789:" not in safe
    print("PASS telegram_token_redaction")


def test_endpoint_requires_link():
    c = TestClient(app)
    r = c.post("/api/telegram/send", json={"text": "x"})
    assert r.status_code == 409
    assert "ba" in r.json()["detail"].lower()
    print("PASS telegram_endpoint_requires_link")


def test_endpoint_uses_linked_chat():
    from app import telegram_links
    import app.main as main_mod

    c = TestClient(app)
    assert c.get("/api/session").status_code == 200
    uid = c.cookies["bm_session"]
    assert telegram_links.set_link(uid, "5551234")
    captured = {}
    orig = main_mod.send_to_telegram
    main_mod.send_to_telegram = lambda chat_id, text, pm=None: captured.update(
        {"chat_id": chat_id, "text": text}) or {"ok": True}
    try:
        r = c.post("/api/telegram/send", json={"text": "selam"})
    finally:
        main_mod.send_to_telegram = orig
        telegram_links.remove_link(uid)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert captured == {"chat_id": "5551234", "text": "selam"}
    print("PASS telegram_endpoint_linked_chat")


def test_whatsapp_endpoint_removed():
    c = TestClient(app)
    r = c.post("/webhook/whatsapp", data={"From": "x", "Body": "NVDA"})
    assert r.status_code == 404, f"WhatsApp endpoint hâlâ var: {r.status_code}"
    print("PASS whatsapp_endpoint_removed")


def main():
    test_whatsapp_endpoint_removed()
    test_send_success_payload()
    test_send_api_error_redacted()
    test_missing_config()
    test_getme_success_and_error()
    test_redact_telegram_token()
    test_endpoint_requires_link()
    test_endpoint_uses_linked_chat()
    print("ALL TELEGRAM TESTS PASSED")


if __name__ == "__main__":
    main()
