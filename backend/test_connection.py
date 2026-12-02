"""CORS ve WebSocket origin izin testleri (5173/5174, localhost/127.0.0.1)."""

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app, allowed_origins


def test_allowlist_contains_frontend_origins():
    origins = allowed_origins()
    for origin in (
        "http://localhost:5173", "http://localhost:5174",
        "http://127.0.0.1:5173", "http://127.0.0.1:5174",
    ):
        assert origin in origins, origin
    assert "*" not in origins
    print("PASS allowlist_frontend_origins")


def test_cors_preflight_5174():
    c = TestClient(app)
    r = c.options("/api/session", headers={
        "Origin": "http://localhost:5174",
        "Access-Control-Request-Method": "GET",
    })
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5174"
    assert r.headers.get("access-control-allow-credentials") == "true"
    print("PASS cors_preflight_5174")


def test_cors_rejects_unknown_origin():
    c = TestClient(app)
    r = c.options("/api/session", headers={
        "Origin": "http://evil.example",
        "Access-Control-Request-Method": "GET",
    })
    assert r.headers.get("access-control-allow-origin") is None
    print("PASS cors_unknown_origin_rejected")


def test_ws_origin_5174_accepted():
    c = TestClient(app)
    c.get("/api/session", headers={"Origin": "http://localhost:5174"})
    try:
        with c.websocket_connect("/ws/debate", headers={"origin": "http://localhost:5174"}):
            pass
    except WebSocketDisconnect as e:
        raise AssertionError(f"5174 WebSocket reddedildi: {e.code}") from e
    print("PASS ws_origin_5174_accepted")


def test_ws_unknown_origin_rejected():
    c = TestClient(app)
    c.get("/api/session")
    try:
        with c.websocket_connect("/ws/debate", headers={"origin": "http://evil.example"}):
            raise AssertionError("yetkisiz origin kabul edildi")
    except WebSocketDisconnect:
        pass
    print("PASS ws_unknown_origin_rejected")


def main():
    test_allowlist_contains_frontend_origins()
    test_cors_preflight_5174()
    test_cors_rejects_unknown_origin()
    test_ws_origin_5174_accepted()
    test_ws_unknown_origin_rejected()
    print("ALL CONNECTION TESTS PASSED")


if __name__ == "__main__":
    main()
