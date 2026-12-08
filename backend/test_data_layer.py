"""Merkezi veri katmanı / orchestrator testleri — tamamı mock, dış ağ yok."""

import asyncio
import time
import datetime

import pandas as pd
import requests

from app import data_layer, tools, providers, cache_utils
from app import agents
from app import moderator


TODAY = datetime.date.today()
AS_OF = str(TODAY - datetime.timedelta(days=2))


def _df():
    idx = pd.date_range(end=TODAY - datetime.timedelta(days=2), periods=90)
    return pd.DataFrame({
        "Open": [10.0] * 90,
        "High": [11.0] * 90,
        "Low": [9.0] * 90,
        "Close": [10.0 + i * 0.1 for i in range(90)],
        "Volume": [1000] * 90,
    }, index=idx)


def _profile():
    return {
        "shortName": "THY", "sector": "Industrials", "industry": "Airlines",
        "regularMarketPrice": 12.5, "revenueGrowth": 0.1, "earningsGrowth": 0.2,
        "grossMargins": 0.3, "operatingMargins": 0.2, "returnOnEquity": 0.15,
        "targetMeanPrice": 15.0, "numberOfAnalystOpinions": 8,
        "recommendationKey": "buy", "debtToEquity": 100, "currentRatio": 1.2,
        "quickRatio": 1.0, "freeCashflow": 1000, "trailingPE": 8.0,
        "priceToBook": 1.1, "priceToSalesTrailing12Months": 0.9,
        "dividendYield": 0.02, "beta": 1.1, "marketCap": 1e11,
    }


def _patch_sources():
    saved = {
        "quote": tools.quote_for_market, "hist": tools.fh_history,
        "info": tools.fh_info, "news": providers.get_news,
        "fred": providers.get_fred_macro, "evds": providers.get_evds_macro,
        "kap": providers.get_kap_filings, "sec": providers.get_sec_filings,
        "fcf": providers.get_sec_free_cash_flow,
    }
    tools.quote_for_market = lambda t, m=None: {
        "c": None, "last_close": 10.0, "is_fallback": True,
        "source": "yfinance-history", "as_of": AS_OF,
    }
    tools.fh_history = lambda t, period="1y": _df()
    tools.fh_info = lambda t, market=None, errors=None: _profile()
    providers.get_news = lambda symbol, market, company=None, limit=10: {
        "available": True, "source": ["newsapi"], "as_of": AS_OF,
        "items": [{"title": "Great growth", "url": "u1", "provider": "newsapi",
                   "published_at": AS_OF}],
        "errors": [], "is_fallback": False,
    }
    providers.get_fred_macro = lambda: {
        "available": False, "source": "static-fallback", "as_of": None,
        "values": {"fed_funds_rate": 5.0}, "observations": {},
        "is_fallback": True, "errors": ["fred_unavailable"],
    }
    providers.get_evds_macro = lambda series=None, days=365: {
        "available": False, "source": "TCMB EVDS", "as_of": None,
        "items": [], "errors": ["evds_key_missing"], "is_fallback": False,
    }
    providers.get_kap_filings = lambda symbol, limit=5: {
        "available": False, "source": "KAP", "as_of": None, "items": [],
        "errors": ["no_api"], "is_fallback": False,
    }
    providers.get_sec_filings = lambda symbol, limit=5: {
        "available": True, "source": "SEC EDGAR", "as_of": "2025-02-20",
        "items": [{"type": "10-K", "filed_at": "2025-02-20",
                   "url": "https://sec/1", "source": "SEC EDGAR"}],
        "errors": [], "is_fallback": False,
    }
    providers.get_sec_free_cash_flow = lambda symbol: {
        "available": True, "source": "SEC EDGAR XBRL", "value": 123.0,
        "operating_cash_flow": 130.0, "capex": 7.0, "currency": "USD",
        "as_of": "2025-01-31", "filed_at": "2025-02-20",
        "concepts": ["ocf", "capex"], "is_fallback": False, "errors": [],
    }
    return saved


def _restore(saved):
    tools.quote_for_market = saved["quote"]
    tools.fh_history = saved["hist"]
    tools.fh_info = saved["info"]
    providers.get_news = saved["news"]
    providers.get_fred_macro = saved["fred"]
    providers.get_evds_macro = saved["evds"]
    providers.get_kap_filings = saved["kap"]
    providers.get_sec_filings = saved["sec"]
    providers.get_sec_free_cash_flow = saved["fcf"]


def test_snapshot_metadata():
    data_layer.clear_cache()
    saved = _patch_sources()
    try:
        snap = data_layer.build_snapshot_sync("THYAO.IS", "BIST")
    finally:
        _restore(saved)

    dq = snap["data_quality"]
    assert snap["currency"] == "TRY"
    assert dq["price"]["kind"] == "last_close"
    assert dq["price"]["is_fallback"] is True
    assert dq["price"]["value"] is None and dq["price"]["last_close"] == 10.0
    assert dq["fallback_used"] is True
    assert "live_price" in dq["missing_fields"]
    assert "turkey_macro" in dq["missing_fields"]
    assert "filings" in dq["missing_fields"]
    assert "macro" in dq["missing_fields"]
    assert any("canlı değil" in w for w in dq["stale_warnings"])
    assert any("statik fallback" in w for w in dq["stale_warnings"])
    assert snap["profile"]["partial"] is False
    assert snap["history"]["is_stale"] is False
    print("PASS snapshot_metadata_fallback_missing_stale")


def test_snapshot_tool_outputs_and_profile():
    saved = _patch_sources()
    try:
        snap = data_layer.build_snapshot_sync("NVDA", "NASDAQ")
    finally:
        _restore(saved)

    assert snap["currency"] == "USD"
    assert snap["data_quality"]["price"]["currency"] == "USD"
    outputs = snap["tool_outputs"]
    for name in (
        "get_growth_metrics", "get_analyst_consensus", "get_positive_catalysts",
        "get_balance_sheet_risks", "get_valuation_vs_sector", "get_recent_red_flags",
        "get_price_data", "compute_technical_indicators",
        "get_macro_indicators", "get_sector_context",
    ):
        assert name in outputs, name
    assert outputs["get_growth_metrics"]["revenue_growth_yoy"] == 0.1
    assert outputs["get_price_data"]["is_fallback"] is True
    assert outputs["get_price_data"]["as_of"] == AS_OF
    assert outputs["get_macro_indicators"]["is_fallback"] is True
    assert snap["filings"]["items"][0]["url"] == "https://sec/1"
    assert snap["financial_metrics"]["free_cash_flow"] == 123.0
    assert snap["financial_metrics"]["as_of"] == "2025-01-31"
    assert outputs["get_balance_sheet_risks"]["free_cash_flow"] == 123.0
    print("PASS snapshot_tool_outputs")


def test_snapshot_cache_and_ttl():
    data_layer.clear_cache()
    saved = _patch_sources()
    try:
        async def go():
            a = await data_layer.get_snapshot_async("THYAO.IS", "BIST")
            b = await data_layer.get_snapshot_async("THYAO.IS", "BIST")
            return a, b

        a, b = asyncio.run(go())
        assert a["snapshot_id"] == b["snapshot_id"], "TTL içinde yeniden üretildi"

        old_ttl = data_layer._TTL_SNAPSHOT
        data_layer._TTL_SNAPSHOT = 0
        try:
            c = asyncio.run(data_layer.get_snapshot_async("THYAO.IS", "BIST"))
        finally:
            data_layer._TTL_SNAPSHOT = old_ttl
        assert c["snapshot_id"] != a["snapshot_id"], "TTL=0'da cache kullanıldı"
    finally:
        _restore(saved)
        data_layer.clear_cache()
    print("PASS snapshot_cache_ttl")


def test_section_ttl_cache():
    cache_utils._cache.clear()
    data_layer.clear_cache()
    saved = _patch_sources()
    calls = {"news": 0}
    base_news = providers.get_news

    def counting(*a, **k):
        calls["news"] += 1
        return base_news(*a, **k)

    providers.get_news = counting
    try:
        data_layer.build_snapshot_sync("THYAO.IS", "BIST")
        data_layer.build_snapshot_sync("THYAO.IS", "BIST")
    finally:
        _restore(saved)
        cache_utils._cache.clear()
        data_layer.clear_cache()

    assert calls["news"] == 1, f"bölüm TTL cache çalışmadı: {calls}"
    print("PASS section_ttl_cache")


def test_request_coalescing():
    data_layer.clear_cache()
    calls = {"n": 0}
    orig = data_layer._build_snapshot_sync

    def slow(symbol, market):
        calls["n"] += 1
        time.sleep(0.15)
        return {"snapshot_id": f"s{calls['n']}", "symbol": symbol, "market": market}

    data_layer._build_snapshot_sync = slow
    try:
        async def go():
            return await asyncio.gather(
                data_layer.get_snapshot_async("NVDA", "NASDAQ"),
                data_layer.get_snapshot_async("NVDA", "NASDAQ"),
            )
        a, b = asyncio.run(go())
    finally:
        data_layer._build_snapshot_sync = orig
        data_layer.clear_cache()

    assert calls["n"] == 1, f"coalescing başarısız: {calls}"
    assert a["snapshot_id"] == b["snapshot_id"] == "s1"
    print("PASS request_coalescing")


class _FakeTool:
    def __init__(self, name):
        self.name = name

    def invoke(self, *a, **k):
        raise AssertionError("snapshot varken sağlayıcı çağrılmamalı")


def test_agents_share_snapshot():
    snapshot = {
        "tool_outputs": {
            "get_macro_indicators": {"values": {"fed_funds_rate": 5.0}},
            "get_growth_metrics": {"revenue_growth_yoy": 0.1},
            "get_recent_red_flags": [{"title": "risk"}],
        },
        "data_quality": {
            "price": {"is_fallback": True},
            "missing_fields": ["live_price"],
        },
    }
    state = {
        "ticker": "THYAO.IS", "current_round": 1, "arguments": [],
        "user_interrupts": [], "market_snapshot": snapshot,
    }

    async def go():
        d1 = await agents.gather_tool_data_async(
            [_FakeTool("get_macro_indicators")], "THYAO.IS", snapshot)
        d2 = await agents.gather_tool_data_async(
            [_FakeTool("get_macro_indicators")], "THYAO.IS", snapshot)
        msgs, used = await agents.create_agent_prompt(
            "bull", "SYS", [_FakeTool("get_growth_metrics")], 0.5, state)
        return d1, d2, msgs, used

    d1, d2, msgs, used = asyncio.run(go())
    assert d1["get_macro_indicators"] is d2["get_macro_indicators"]
    assert used == ["get_growth_metrics"]
    assert "VERİ KALİTESİ" in msgs[1]["content"]
    assert "Canlı fiyat gibi sunma" in msgs[1]["content"]
    print("PASS agents_share_snapshot")


def test_m3_provider_errors_not_swallowed():
    cache_utils._cache.clear()
    orig = tools.fh_get
    tools.fh_get = lambda path, params: (_ for _ in ()).throw(ConnectionError("down"))
    errors = []
    try:
        info = tools.fh_info("NVDA", "NASDAQ", errors)
    finally:
        tools.fh_get = orig

    assert errors, "sağlayıcı hataları kaydedilmedi"
    assert len(errors) >= 5
    assert "regularMarketPrice" in info
    print("PASS m3_partial_errors_recorded")


def test_m7_transient_classification():
    class HttpErr(Exception):
        def __init__(self, status):
            super().__init__(f"HTTP {status}")
            self.response = type("R", (), {"status_code": status})()

    assert moderator._is_transient_error(requests.Timeout()) is True
    assert moderator._is_transient_error(HttpErr(503)) is True
    assert moderator._is_transient_error(HttpErr(429)) is True
    assert moderator._is_transient_error(HttpErr(400)) is False
    assert moderator._is_transient_error(ValueError("bad ticker")) is False
    print("PASS m7_transient_classification")


def test_m8_bist_negative_cache():
    cache_utils._cache.clear()
    calls = {"n": 0}

    def empty(_ticker):
        calls["n"] += 1
        return {}

    orig = tools._yf_quote_summary
    tools._yf_quote_summary = empty
    try:
        tools.fh_info("THYAO.IS", "BIST")
        tools.fh_info("THYAO.IS", "BIST")
    finally:
        tools._yf_quote_summary = orig
        cache_utils._cache.clear()

    assert calls["n"] == 1, f"negatif cache çalışmadı: {calls}"
    print("PASS m8_bist_negative_cache")


def main():
    test_snapshot_metadata()
    test_snapshot_tool_outputs_and_profile()
    test_snapshot_cache_and_ttl()
    test_section_ttl_cache()
    test_request_coalescing()
    test_agents_share_snapshot()
    test_m3_provider_errors_not_swallowed()
    test_m7_transient_classification()
    test_m8_bist_negative_cache()
    print("ALL DATA LAYER TESTS PASSED")


if __name__ == "__main__":
    main()
