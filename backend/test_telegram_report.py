"""Kullanıcı isteğiyle Telegram raporu — mock/entegrasyon testleri (ağ yok)."""

import os
import pathlib

DB_FILE = "test_tg_report.db"
try:
    pathlib.Path(DB_FILE).unlink()
except OSError:
    pass
os.environ["DATABASE_URL"] = f"sqlite:///./{DB_FILE}"
os.environ["TELEGRAM_CHAT_ID"] = "999888777"

from fastapi.testclient import TestClient  # noqa: E402

import app.main as main_mod  # noqa: E402
from app import report_store, telegram_links, telegram_bot  # noqa: E402

SYNTH = {
    "verdict": "BUY",
    "summary_one_line": "Test özeti",
    "confidence_score": 55.0,
    "market": "NASDAQ",
    "first_round_arguments": [
        {"agent": "bull", "stance": "bullish", "main_thesis": "Büyüme güçlü"},
        {"agent": "bear", "stance": "bearish", "main_thesis": "Değerleme yüksek"},
    ],
    "key_risk_factors": [{"agent": "bear", "point": "Faiz riski"}],
    "unresolved_contradictions": [{"topic": "büyüme yorumu"}],
    "data_quality": {"sources": ["finnhub", "yfinance"], "missing_fields": [],
                     "fallback_used": False, "market": "NASDAQ"},
    "disclaimer": "Yatırım tavsiyesi değildir.",
}


def _session(client):
    assert client.get("/api/session").status_code == 200
    return client.cookies["bm_session"]


def _link(client, chat="123123"):
    uid = _session(client)
    assert telegram_links.set_link(uid, chat)
    return uid


def test_bootstrap_and_isolation():
    a = TestClient(main_mod.app)
    uid_a = _session(a)
    r = a.get("/api/telegram/link")
    assert r.json()["linked"] is True  # env chat ilk oturuma atandı
    assert "chat" not in r.json()

    b = TestClient(main_mod.app)
    uid_b = _session(b)
    assert b.get("/api/telegram/link").json()["linked"] is False
    assert uid_a != uid_b
    print("PASS bootstrap_and_isolation")


def test_code_link_via_bot_handler():
    b = TestClient(main_mod.app)
    uid_b = _session(b)
    r = b.post("/api/telegram/link/code")
    assert r.status_code == 200
    code = r.json()["code"]

    sent = []
    orig_send = telegram_bot.send_to_telegram
    telegram_bot.send_to_telegram = lambda chat_id, text, pm=None: sent.append(
        (chat_id, text)) or {"ok": True}
    try:
        import asyncio
        asyncio.run(telegram_bot.handle_telegram_update({
            "message": {"chat": {"id": 777123}, "text": f"/start {code}"}
        }))
    finally:
        telegram_bot.send_to_telegram = orig_send

    assert telegram_links.get_link(uid_b) == "777123"
    assert b.get("/api/telegram/link").json()["linked"] is True
    assert sent and "bağlandı" in sent[0][1].lower()
    print("PASS code_link_via_bot_handler")


def test_report_session_isolation():
    a = TestClient(main_mod.app)
    uid_a = _session(a)
    b = TestClient(main_mod.app)
    uid_b = _link(b, "444555")
    assert uid_a != uid_b

    sid = "session_A"
    report_store.save(uid_a, sid, {
        "ticker": "NVDA", "market": "NASDAQ", "created_at": "2026-12-01T10:00:00Z",
        "synthesis": SYNTH,
    })
    # B, A'nın session_id'sini bilse bile raporu alamaz (oturum anahtarı)
    orig = main_mod.send_to_telegram
    main_mod.send_to_telegram = lambda c, t, pm=None: {"ok": True, "message_id": 1}
    try:
        r = b.post("/api/telegram/report", json={"session_id": sid})
    finally:
        main_mod.send_to_telegram = orig
    assert r.status_code == 404, r.text
    print("PASS report_session_isolation")


def test_report_send_and_no_duplicate_inflight():
    a = TestClient(main_mod.app)
    uid = _link(a, "666777")
    sid = "session_send"
    report_store.save(uid, sid, {
        "ticker": "NVDA", "market": "NASDAQ", "created_at": "2026-12-01T10:00:00Z",
        "synthesis": SYNTH,
    })
    sent = []
    orig = main_mod.send_to_telegram
    main_mod.send_to_telegram = lambda c, t, pm=None: sent.append((c, t)) or {
        "ok": True, "message_id": 5}
    try:
        # aynı istek in-flight ise 409
        key = (uid, sid)
        main_mod._report_inflight.add(key)
        dup = a.post("/api/telegram/report", json={"session_id": sid})
        assert dup.status_code == 409
        main_mod._report_inflight.discard(key)

        r = a.post("/api/telegram/report", json={"session_id": sid})
    finally:
        main_mod.send_to_telegram = orig
    assert r.status_code == 200 and r.json()["ok"] is True
    assert len(sent) == 1, f"mesaj sayısı {len(sent)}"
    text = sent[0][1]
    assert "NVDA" in text and "NASDAQ" in text and "ALIŞ" in text
    assert "Çözülmemiş çelişkiler" in text
    print("PASS report_send_no_duplicate")


def test_unlinked_and_api_error():
    c = TestClient(main_mod.app)
    _session(c)
    # bağlı değil (A ve B zaten bağlandı; bu yeni oturum)
    r = c.post("/api/telegram/report", json={"session_id": "x"})
    assert r.status_code == 409

    # bağla, sonra API hatası
    uid = c.cookies["bm_session"]
    assert telegram_links.set_link(uid, "111222")
    report_store.save(uid, "sid_err", {
        "ticker": "THYAO.IS", "market": "BIST", "created_at": "2026-12-01T10:00:00Z",
        "synthesis": {**SYNTH, "market": "BIST"},
    })
    orig = main_mod.send_to_telegram
    main_mod.send_to_telegram = lambda ch, t, pm=None: {
        "ok": False, "status": 400, "error": "chat not found"}
    try:
        r = c.post("/api/telegram/report", json={"session_id": "sid_err"})
    finally:
        main_mod.send_to_telegram = orig
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["error"] == "chat not found"
    print("PASS unlinked_and_api_error")


def test_unlink():
    c = TestClient(main_mod.app)
    uid = _session(c)
    telegram_links.set_link(uid, "333444")
    assert c.delete("/api/telegram/link").json()["linked"] is False
    assert c.get("/api/telegram/link").json()["linked"] is False
    assert telegram_links.get_link(uid) is None
    print("PASS unlink")


def test_long_message_chunking():
    many = [{"agent": f"a{i}", "point": "risk " * 60} for i in range(60)]
    msgs = telegram_bot.format_report_messages(
        "NVDA", "NASDAQ", "2026-12-01T10:00:00Z",
        {**SYNTH, "summary_one_line": "uzun " * 2000, "key_risk_factors": many},
    )
    assert len(msgs) > 1
    assert all(len(m) <= telegram_bot.REPORT_MAX_LEN for m in msgs)
    print("PASS long_message_chunking")


def main():
    try:
        test_bootstrap_and_isolation()
        test_code_link_via_bot_handler()
        test_report_session_isolation()
        test_report_send_and_no_duplicate_inflight()
        test_unlinked_and_api_error()
        test_unlink()
        test_long_message_chunking()
    finally:
        try:
            pathlib.Path(DB_FILE).unlink()
        except OSError:
            pass
    print("ALL TELEGRAM REPORT TESTS PASSED")


if __name__ == "__main__":
    main()
