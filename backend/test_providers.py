"""Sağlayıcı adaptörleri testleri — tamamı mock, dış ağ yok."""

import os
import datetime

import pandas as pd

from app import providers, tools, cache_utils


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def _routes(routes):
    def fake_get(url, **kw):
        for frag, payload in routes.items():
            if frag in url:
                return FakeResp(payload)
        raise AssertionError(f"beklenmeyen URL: {url}")
    return fake_get


def test_sec_success():
    cache_utils._cache.clear()
    orig = providers.requests.get
    providers.requests.get = _routes({
        "company_tickers.json": {"0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"}},
        "submissions": {"filings": {"recent": {
            "form": ["10-K", "8-K", "S-1"],
            "filingDate": ["2025-02-20", "2025-02-15", "2025-01-01"],
            "reportDate": ["2025-01-31", "", ""],
            "accessionNumber": ["0001045810-25-000001", "0001045810-25-000002", "x"],
            "primaryDocument": ["nvda-10k.htm", "nvda-8k.htm", "s1.htm"],
        }}},
    })
    try:
        res = providers.get_sec_filings("NVDA", limit=2)
    finally:
        providers.requests.get = orig
        cache_utils._cache.clear()

    assert res["available"] is True
    assert len(res["items"]) == 2
    first = res["items"][0]
    assert first["type"] == "10-K"
    assert first["filed_at"] == "2025-02-20"
    assert first["period"] == "2025-01-31"
    assert first["url"].startswith("https://www.sec.gov/Archives/edgar/data/1045810/")
    print("PASS sec_success")


def test_sec_unknown_and_error():
    cache_utils._cache.clear()
    orig = providers.requests.get
    providers.requests.get = _routes({"company_tickers.json": {"0": {"cik_str": 1, "ticker": "AAA", "title": "A"}}})
    try:
        assert providers.get_sec_filings("ZZZZ")["available"] is False
    finally:
        providers.requests.get = orig
        cache_utils._cache.clear()

    providers.requests.get = lambda *a, **k: (_ for _ in ()).throw(ConnectionError("down"))
    try:
        res = providers.get_sec_filings("AAA")
        assert res["available"] is False and res["errors"]
    finally:
        providers.requests.get = orig
        cache_utils._cache.clear()
    print("PASS sec_unknown_and_error")


def test_sec_free_cash_flow():
    cache_utils._cache.clear()
    orig = providers.requests.get
    ocf_payload = {"units": {"USD": [{
        "start": "2025-01-01", "end": "2025-12-31", "val": 1300,
        "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-02-01",
    }]}}
    capex_payload = {"units": {"USD": [{
        "start": "2025-01-01", "end": "2025-12-31", "val": 300,
        "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-02-01",
    }]}}

    def fake_get(url, **kw):
        if "company_tickers.json" in url:
            return FakeResp({"0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA"}})
        if "NetCashProvidedByUsedInOperatingActivities" in url:
            return FakeResp(ocf_payload)
        if "PaymentsToAcquirePropertyPlantAndEquipment" in url:
            return FakeResp(capex_payload)
        raise AssertionError(f"beklenmeyen URL: {url}")

    providers.requests.get = fake_get
    try:
        res = providers.get_sec_free_cash_flow("NVDA")
    finally:
        providers.requests.get = orig
        cache_utils._cache.clear()

    assert res["available"] is True
    assert res["value"] == 1000.0  # 1300 - 300
    assert res["as_of"] == "2025-12-31"
    assert res["filed_at"] == "2026-02-01"
    assert res["source"] == "SEC EDGAR XBRL"
    print("PASS sec_free_cash_flow")


def test_kap_adapter():
    old = os.environ.pop("KAP_API_URL", None)
    try:
        res = providers.get_kap_filings("THYAO.IS")
        assert res["available"] is False and "KAP_API_URL" in res["reason"]
    finally:
        if old is not None:
            os.environ["KAP_API_URL"] = old

    os.environ["KAP_API_URL"] = "https://kap.example/api"
    orig = providers.requests.get
    captured = {}

    def kap_get(url, **kw):
        captured.update(kw.get("params") or {})
        return FakeResp({"items": [{
            "type": "Finansal Rapor", "title": "2024/12",
            "published_at": "2025-02-10", "url": "https://kap.example/doc/1", "id": "1",
        }]})

    providers.requests.get = kap_get
    try:
        res = providers.get_kap_filings("THYAO.IS")
        assert res["available"] and res["items"][0]["filed_at"] == "2025-02-10"
        assert res["items"][0]["url"].endswith("/doc/1")
        assert captured["ticker"] == "THYAO"  # .IS soyulur, sembol eşleşmesi
    finally:
        providers.requests.get = orig

    # Boş bildirim listesi
    providers.requests.get = lambda url, **kw: FakeResp({"items": []})
    try:
        empty = providers.get_kap_filings("THYAO.IS")
        assert empty["available"] is True and empty["items"] == []
        assert empty["as_of"] is None
    finally:
        providers.requests.get = orig

    # Erişim hatası
    providers.requests.get = lambda *a, **k: (_ for _ in ()).throw(ConnectionError("down"))
    try:
        err = providers.get_kap_filings("THYAO.IS")
        assert err["available"] is False and err["errors"]
        assert err["is_fallback"] is False
    finally:
        providers.requests.get = orig
        os.environ.pop("KAP_API_URL", None)
    print("PASS kap_adapter")


def test_evds():
    old_key = os.environ.pop("EVDS_API_KEY", None)
    old_series = os.environ.pop("EVDS_SERIES", None)
    try:
        res = providers.get_evds_macro()
        assert res["available"] is False and "EVDS_API_KEY" in res["reason"]
    finally:
        if old_key is not None:
            os.environ["EVDS_API_KEY"] = old_key
        if old_series is not None:
            os.environ["EVDS_SERIES"] = old_series

    os.environ["EVDS_API_KEY"] = "test-key"
    os.environ["EVDS_SERIES"] = "TP.FG.J0"
    orig = providers.requests.get
    providers.requests.get = _routes({"evds": {"items": [{
        "Tarih": "2025-01-15", "TP.FG.J0": "123.45",
    }]}})
    try:
        res = providers.get_evds_macro()
        assert res["available"] is True
        assert res["items"][0]["date"] == "2025-01-15"
        assert res["as_of"] == "2025-01-15"
    finally:
        providers.requests.get = orig
        os.environ.pop("EVDS_API_KEY", None)
        os.environ.pop("EVDS_SERIES", None)
    print("PASS evds_observation_date")


def test_fred_static_fallback_and_real():
    old = os.environ.pop("FRED_API_KEY", None)
    try:
        res = providers.get_fred_macro()
        assert res["available"] is False
        assert res["is_fallback"] is True
        assert res["source"] == "static-fallback"
        assert res["as_of"] is None  # statik değer güncel gibi sunulmaz
        assert "fed_funds_rate" in res["values"]
    finally:
        if old is not None:
            os.environ["FRED_API_KEY"] = old
    print("PASS fred_static_fallback_separation")

    os.environ["FRED_API_KEY"] = "test-fred"
    import fredapi

    idx = pd.to_datetime([f"2024-{m:02d}-01" for m in range(1, 13)] +
                         [f"2025-{m:02d}-01" for m in range(1, 13)])

    class FakeFred:
        def __init__(self, api_key=None):
            pass

        def get_series(self, code):
            return pd.Series([float(i) for i in range(1, 25)], index=idx)

    orig_fred = fredapi.Fred
    fredapi.Fred = FakeFred
    try:
        res = providers.get_fred_macro()
        assert res["available"] is True
        assert res["source"] == "FRED"
        assert res["as_of"] == "2025-12-01"
        assert res["observations"]["fed_funds_rate"] == "2025-12-01"
    finally:
        fredapi.Fred = orig_fred
        os.environ.pop("FRED_API_KEY", None)
    print("PASS fred_observations")


def test_news_dedupe():
    class FakeNewsApi:
        def get_everything(self, **kw):
            return {"articles": [
                {"title": "Same", "url": "https://x/1", "source": {"name": "S"}, "publishedAt": "2025-01-02T00:00:00Z"},
                {"title": "Same", "url": "https://x/1", "source": {"name": "S"}, "publishedAt": "2025-01-02T00:00:00Z"},
                {"title": "Other", "url": "https://x/2", "source": {"name": "S"}, "publishedAt": "2025-01-01T00:00:00Z"},
            ]}

    orig = tools.get_newsapi
    tools.get_newsapi = lambda: FakeNewsApi()
    try:
        res = providers.get_news("THYAO.IS", "BIST")
    finally:
        tools.get_newsapi = orig

    assert len(res["items"]) == 2, res["items"]
    assert res["items"][0]["url"] == "https://x/1"
    assert res["items"][0]["published_at"] == "2025-01-02T00:00:00Z"
    assert res["items"][0]["source"] == "S"
    print("PASS news_dedupe_metadata")


def test_news_finnhub_fallback():
    orig_news = tools.get_newsapi
    orig_fh = tools.fh_get
    tools.get_newsapi = lambda: None
    tools.fh_get = lambda path, params: [{
        "headline": "NVDA beats", "url": "https://f/1", "source": "F",
        "datetime": 1700000000,
    }]
    try:
        res = providers.get_news("NVDA", "NASDAQ")
    finally:
        tools.get_newsapi = orig_news
        tools.fh_get = orig_fh

    assert res["items"][0]["provider"] == "finnhub"
    assert res["items"][0]["published_at"].startswith("2023-11-14")
    print("PASS news_finnhub_fallback")


def main():
    test_sec_success()
    test_sec_unknown_and_error()
    test_sec_free_cash_flow()
    test_kap_adapter()
    test_evds()
    test_fred_static_fallback_and_real()
    test_news_dedupe()
    test_news_finnhub_fallback()
    print("ALL PROVIDER TESTS PASSED")


if __name__ == "__main__":
    main()
