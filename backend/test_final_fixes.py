"""Final düzeltmelerinin regresyon testleri (ağ ve LLM çağrısı yapmaz)."""
import asyncio
import atexit
import os
import pathlib
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5174")
# Gerçek borsa.db'ye dokunmamak için geçici veritabanı
DB_FILE = "test_final_fixes.db"
os.environ["DATABASE_URL"] = f"sqlite:///./{DB_FILE}"
atexit.register(lambda: pathlib.Path(DB_FILE).unlink(missing_ok=True))

from fastapi.testclient import TestClient  # noqa: E402

from app import llm_manager, tools, moderator, debate_sessions, report_store, telegram_bot  # noqa: E402
from app.agents import parse_agent_response  # noqa: E402
from app.main import app  # noqa: E402


def test_content_to_text_handles_list_parts():
    parts = [{"type": "text", "text": "Merhaba "}, "dünya", {"type": "thinking", "text": "x"}]
    assert llm_manager.content_to_text(parts) == "Merhaba dünya"
    assert llm_manager.content_to_text(None) == ""
    assert llm_manager.content_to_text("düz") == "düz"


def test_parse_agent_response_accepts_list_content_after_normalize():
    msg = SimpleNamespace(content=[{"type": "text", "text": 'Konuşma\n---METADATA---\n{"stance": "bullish", "main_thesis": "Tez"}'}])
    llm_manager._normalize_content(msg)
    arg = parse_agent_response(msg, "bull", 1)
    assert arg["stance"] == "bullish" and arg["main_thesis"] == "Tez"


def test_finnhub_percent_and_debt_units():
    assert abs(tools._pct(93.33) - 0.9333) < 1e-9
    assert tools._pct(None) is None
    assert abs(tools._ratio_to_pct(0.0538) - 5.38) < 1e-9

    responses = {
        "/stock/profile2": {"ticker": "NVDA", "name": "NVIDIA"},
        "/stock/metric": {"metric": {"roeTTM": 106.67, "revenueGrowthTTMYoy": 93.33,
                                     "totalDebt/totalEquityAnnual": 0.0538}},
        "/stock/price-target": {},
        "/stock/recommendation": [],
        "/quote": {"c": 125.0},
    }
    tools.cache_utils._cache.clear()
    with patch.object(tools, "_safe_fh", lambda path, params, errors=None: responses[path]):
        info = tools.fh_info("NVDA", "NASDAQ")
    assert abs(info["returnOnEquity"] - 1.0667) < 1e-9
    assert abs(info["revenueGrowth"] - 0.9333) < 1e-9
    assert abs(info["debtToEquity"] - 5.38) < 1e-9
    assert info["grossMargins"] is None, "eksik metrik 0 değil None olmalı"
    tools.cache_utils._cache.clear()


def test_synthesis_fallback_when_llm_fails():
    round1 = [
        {"agent_name": "bull", "round": 1, "stance": "bullish", "main_thesis": "Büyüme güçlü", "risks": ["Rekabet"]},
        {"agent_name": "bear", "round": 1, "stance": "bearish", "main_thesis": "Değerleme yüksek", "risks": []},
        {"agent_name": "technical", "round": 1, "stance": "bullish", "main_thesis": "Trend yukarı", "risks": []},
        {"agent_name": "macro", "round": 1, "stance": "neutral", "main_thesis": "Faiz yüksek", "risks": []},
    ]
    state = {"arguments": round1, "contradictions": [], "second_round_responses": [],
             "market_snapshot": {}, "session_id": "s-fallback"}

    async def boom(*a, **k):
        raise llm_manager.LLMUnavailableError("kota doldu")

    with patch.object(llm_manager, "ainvoke", boom):
        out = asyncio.run(moderator.synthesize(state))
    syn = out["synthesis"]
    assert syn["no_report"] is False
    assert syn["synthesis_fallback"] is True
    assert syn["verdict"] == "HOLD"
    assert syn["bull_case"] == "Büyüme güçlü"


def test_session_interrupts_are_capped_and_reach_prompt():
    s = debate_sessions.DebateSession(session_id="s-int", user_id="u" * 24, ticker="NVDA")
    for i in range(12):
        s.add_interrupt("bull", f"itiraz {i}")
    assert len(s.interrupts) == 10
    debate_sessions._sessions["s-int"] = s
    try:
        assert len(moderator._user_interrupts({"session_id": "s-int"})) == 10
        assert "KULLANICI İTİRAZLARI" in moderator._interrupts_prompt(s.interrupts)
    finally:
        debate_sessions._sessions.pop("s-int", None)


def test_finished_sessions_are_pruned():
    old = debate_sessions.DebateSession(session_id="old", user_id="u" * 24, ticker="A",
                                        status="completed", created_at=time.time() - 3 * 3600)
    debate_sessions._sessions["old"] = old
    asyncio.run(debate_sessions.get_or_create("new", "u" * 24, "B"))
    assert "old" not in debate_sessions._sessions
    debate_sessions._sessions.pop("new", None)


def test_report_store_persists_in_sqlite():
    report_store.clear()
    report_store.save("user-a", "sess-1", {"ticker": "NVDA", "synthesis": {"verdict": "HOLD"}})
    assert report_store.get("user-a", "sess-1")["synthesis"]["verdict"] == "HOLD"
    assert report_store.get("user-b", "sess-1") is None
    report_store.clear()


def test_webhook_disabled_without_secret_and_checks_header():
    client = TestClient(app)
    with patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": ""}):
        assert client.post("/webhook/telegram", json={}).status_code == 404
    with patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": "gizli"}):
        assert client.post("/webhook/telegram", json={}).status_code == 403
        r = client.post("/webhook/telegram", json={},
                        headers={"X-Telegram-Bot-Api-Secret-Token": "gizli"})
        assert r.status_code == 200


def test_telegram_rate_limit():
    telegram_bot._last_request.clear()
    assert telegram_bot._rate_limit_wait("123") == 0
    telegram_bot._last_request["123"] = time.monotonic()
    assert telegram_bot._rate_limit_wait("123") > 0
    telegram_bot._last_request.clear()


def test_health_reports_configuration_without_values():
    client = TestClient(app)
    with patch.dict(os.environ, {"FINNHUB_API_KEY": "your_finnhub_api_key_here", "FRED_API_KEY": "abc"}):
        body = client.get("/api/health").json()
    assert body["apis_available"]["finnhub"] is False
    assert body["apis_available"]["fred"] is True
    assert "abc" not in str(body)


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  FAIL  {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    if not failed:
        print("ALL FINAL FIX TESTS PASSED")
    sys.exit(failed)
