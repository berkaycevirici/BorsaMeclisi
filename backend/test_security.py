"""Güvenlik / kullanıcı izolasyonu testleri.

Ağ yok; TestClient ile gerçek FastAPI endpoint'leri, geçici SQLite dosyası.
"""

import os
import pathlib

DB_FILE = "test_security.db"
os.environ["DATABASE_URL"] = f"sqlite:///./{DB_FILE}"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from app.main import app, allowed_origins  # noqa: E402
from app.redact import redact  # noqa: E402
from app import markets  # noqa: E402

_orig_detect = markets._detect_market


def _fake_detect(raw: str):
    market = markets.NASDAQ if raw.upper() == "NVDA" else markets.BIST
    return markets.Detection(markets=frozenset({market}), found=True)


markets._detect_market = _fake_detect


def _cleanup():
    try:
        pathlib.Path(DB_FILE).unlink()
    except OSError:
        pass


def test_cookie_identity_and_isolation():
    a = TestClient(app)
    b = TestClient(app)

    r = a.post("/api/portfolio", json={"ticker": "NVDA", "quantity": 2, "avg_price": 100})
    assert r.status_code == 200, r.text
    assert "bm_session" in a.cookies, "oturum çerezi verilmedi"
    a_cookie = a.cookies["bm_session"]
    assert len(a_cookie) >= 20

    items_a = a.get("/api/portfolio").json()
    assert items_a and items_a[0]["ticker"] == "NVDA"
    assert items_a[0]["quantity"] == 2 and items_a[0]["avg_price"] == 100

    # Kullanıcı B, kullanıcı A'nın verisini göremez
    assert b.get("/api/portfolio").json() == []

    # B, A'nın sembolünü silemez
    assert b.delete("/api/portfolio/NVDA").status_code == 200
    assert [i["ticker"] for i in a.get("/api/portfolio").json()] == ["NVDA"]

    # B, gövde/query ile A'nın user_id'sini taklit edemez (yok sayılır)
    r = b.post("/api/portfolio", json={
        "ticker": "THYAO", "user_id": a_cookie, "quantity": 1,
    })
    assert r.status_code == 200, r.text
    assert [i["ticker"] for i in a.get("/api/portfolio").json()] == ["NVDA"]
    assert [i["ticker"] for i in b.get(f"/api/portfolio?user_id={a_cookie}").json()] == ["THYAO.IS"]
    print("PASS cookie_identity_isolation")


def test_invalid_cookie_replaced():
    c = TestClient(app)
    c.cookies.set("bm_session", "x")  # geçersiz kısa değer
    r = c.get("/api/portfolio")
    assert r.status_code == 200
    new_cookie = r.cookies.get("bm_session")
    assert new_cookie and new_cookie != "x" and len(new_cookie) >= 20
    print("PASS invalid_cookie_replaced")


def test_redaction():
    dummy = "AIzaThisIsADummyKey1234567890abcdef"
    text = f"GET https://api.example/x?symbol=NVDA&token=SECRETVALUE123 failed key={dummy}"
    safe = redact(text)
    assert "SECRETVALUE123" not in safe
    assert dummy not in safe
    assert "token=***" in safe
    assert redact("normal hata mesajı") == "normal hata mesajı"
    print("PASS redaction")


def test_cors_configuration():
    assert "*" not in allowed_origins()
    os.environ["CORS_ORIGINS"] = "http://localhost:5173,https://example.com"
    try:
        assert allowed_origins() == ["http://localhost:5173", "https://example.com"]
    finally:
        os.environ["CORS_ORIGINS"] = "http://localhost:5173"
    print("PASS cors_configuration")


def test_ws_origin_rejected():
    c = TestClient(app)
    try:
        with c.websocket_connect("/ws/debate", headers={"origin": "http://evil.example"}):
            raise AssertionError("yetkisiz origin kabul edildi")
    except WebSocketDisconnect:
        pass
    print("PASS ws_origin_rejected")


def main():
    try:
        test_ws_origin_rejected()
        test_cookie_identity_and_isolation()
        test_invalid_cookie_replaced()
        test_redaction()
        test_cors_configuration()
    finally:
        markets._detect_market = _orig_detect
        _cleanup()
    print("ALL SECURITY TESTS PASSED")


if __name__ == "__main__":
    main()
