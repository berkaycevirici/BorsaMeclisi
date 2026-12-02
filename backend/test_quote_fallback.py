"""Fallback fiyat meta verisi testleri (ağ erişimi yok)."""

import asyncio
import datetime

import pandas as pd

from app import markets
from app import tools
from app import main as api


def _df():
    idx = pd.to_datetime(["2026-01-01", "2026-01-02"])
    return pd.DataFrame({"Close": [9.5, 10.0], "Volume": [100, 200]}, index=idx)


def test_bist_fallback_metadata():
    orig_info, orig_hist = tools.fh_info, tools.fh_history
    tools.fh_info = lambda t, market=None: {}
    tools.fh_history = lambda t, period="1y": _df()
    try:
        q = tools.quote_for_market("THYAO.IS", markets.BIST)
    finally:
        tools.fh_info, tools.fh_history = orig_info, orig_hist

    assert q["c"] is None, q
    assert q["last_close"] == 10.0, q
    assert q["is_fallback"] is True, q
    assert q["source"] == "yfinance-history", q
    assert q["as_of"] == "2026-01-02", q
    print("PASS bist_fallback_metadata")


def test_bist_live_metadata():
    orig_info = tools.fh_info
    tools.fh_info = lambda t, market=None: {"regularMarketPrice": 12.5}
    try:
        q = tools.quote_for_market("THYAO.IS", markets.BIST)
    finally:
        tools.fh_info = orig_info

    assert q["c"] == 12.5 and q["is_fallback"] is False and q["last_close"] is None
    assert q["source"] == "yfinance-quote-summary"
    print("PASS bist_live_metadata")


def test_nasdaq_metadata():
    orig_get = tools.fh_get
    tools.fh_get = lambda path, params: {"c": 100.0, "dp": 1.2, "t": 1700000000}
    try:
        q = tools.quote_for_market("NVDA", markets.NASDAQ)
    finally:
        tools.fh_get = orig_get

    assert q["c"] == 100.0 and q["is_fallback"] is False
    assert q["source"] == "finnhub"
    assert q["as_of"].endswith("Z") and q["as_of"].startswith("2023-11-14")
    print("PASS nasdaq_metadata")


def test_endpoints_preserve_metadata():
    async def fake_resolve(ticker):
        return markets.MarketSymbol(input=ticker, market=markets.BIST, symbol="THYAO.IS")

    meta = {
        "c": None, "last_close": 10.0, "is_fallback": True,
        "source": "yfinance-history", "as_of": "2026-01-02",
        "market": "BIST", "symbol": "THYAO.IS",
    }

    orig_resolve = api.resolve_market_symbol
    orig_quote = tools.quote_for_market
    orig_info = tools.fh_info
    orig_manip = api.check_manipulation
    api.resolve_market_symbol = fake_resolve
    tools.quote_for_market = lambda t, m=None: dict(meta)
    tools.fh_info = lambda t, market=None: {}
    api.check_manipulation = lambda t: {"risk_score": 0, "risk_level": "DÜŞÜK"}
    try:
        quote_resp = asyncio.run(api.get_quote("THYAO.IS"))
        quick_resp = asyncio.run(api.quick_analysis("THYAO.IS"))
    finally:
        api.resolve_market_symbol = orig_resolve
        tools.quote_for_market = orig_quote
        tools.fh_info = orig_info
        api.check_manipulation = orig_manip

    assert quote_resp["c"] is None and quote_resp["last_close"] == 10.0
    assert quote_resp["is_fallback"] is True
    for key in ("current_price", "last_close", "is_fallback", "price_source", "price_as_of"):
        assert key in quick_resp, key
    assert quick_resp["current_price"] is None
    assert quick_resp["last_close"] == 10.0
    assert quick_resp["is_fallback"] is True
    assert quick_resp["price_source"] == "yfinance-history"
    assert quick_resp["price_as_of"] == "2026-01-02"
    print("PASS endpoints_preserve_metadata")


def main():
    test_bist_fallback_metadata()
    test_bist_live_metadata()
    test_nasdaq_metadata()
    test_endpoints_preserve_metadata()
    print("ALL QUOTE FALLBACK TESTS PASSED")


if __name__ == "__main__":
    main()
