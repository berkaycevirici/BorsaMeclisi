"""
Verify that fh_info and fh_history cache their results so concurrent
agent fan-out doesn't trigger multiple Finnhub requests (429 fix).
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from unittest.mock import patch, MagicMock
import pandas as pd

import app.cache_utils as cache_utils
from app.tools import fh_info, fh_history


def _clear_cache():
    cache_utils._cache.clear()


FAKE_PROFILE = {"ticker": "AAPL", "name": "Apple Inc.", "finnhubIndustry": "Technology", "marketCapitalization": 2800000}
FAKE_METRICS = {"metric": {"peTTM": 28.0, "roeTTM": 1.5, "beta": 1.2}}
FAKE_PT = {"targetMean": 210.0}
FAKE_RECS = [{"buy": 30, "strongBuy": 10, "hold": 5, "sell": 2, "strongSell": 1}]
FAKE_QUOTE = {"c": 185.0}

FAKE_CANDLE = {
    "s": "ok",
    "c": [180.0, 182.0, 185.0],
    "h": [182.0, 184.0, 187.0],
    "l": [178.0, 180.0, 183.0],
    "o": [179.0, 181.0, 184.0],
    "v": [1e6, 1.1e6, 1.2e6],
    "t": [1700000000, 1700086400, 1700172800],
}


def _mock_fh_get(path, params):
    if path == "/stock/profile2":
        return FAKE_PROFILE
    if path == "/stock/metric":
        return FAKE_METRICS
    if path == "/stock/price-target":
        return FAKE_PT
    if path == "/stock/recommendation":
        return FAKE_RECS
    if path == "/quote":
        return FAKE_QUOTE
    if path == "/stock/candle":
        return FAKE_CANDLE
    return {}


# ---------------------------------------------------------------------------
# fh_info
# ---------------------------------------------------------------------------

def test_fh_info_caches_on_first_call():
    _clear_cache()
    with patch("app.tools.fh_get", side_effect=_mock_fh_get):
        result = fh_info("AAPL")
    assert result["symbol"] == "AAPL"
    assert cache_utils.has("_fh_info_AAPL"), "fh_info result must be stored in cache"


def test_fh_info_second_call_skips_network():
    _clear_cache()
    call_count = 0

    def counting_fh_get(path, params):
        nonlocal call_count
        call_count += 1
        return _mock_fh_get(path, params)

    with patch("app.tools.fh_get", side_effect=counting_fh_get):
        fh_info("AAPL")   # first — hits network (5 sub-calls)
        calls_after_first = call_count
        fh_info("AAPL")   # second — must use cache entirely

    assert call_count == calls_after_first, (
        f"Second fh_info call made {call_count - calls_after_first} extra network calls; expected 0"
    )


def test_fh_info_moderator_prefetch_warms_tool_cache():
    """moderator_dispatch prefetches fh_info before fan-out; 4 agents must hit cache only."""
    _clear_cache()
    call_count = 0

    def counting_fh_get(path, params):
        nonlocal call_count
        call_count += 1
        return _mock_fh_get(path, params)

    with patch("app.tools.fh_get", side_effect=counting_fh_get):
        fh_info("NVDA")                   # moderator_dispatch prefetch
        calls_after_prefetch = call_count
        for _ in range(4):
            fh_info("NVDA")               # 4 parallel agents — all cache hits

    assert call_count == calls_after_prefetch, (
        f"Agent calls triggered {call_count - calls_after_prefetch} extra network calls; expected 0"
    )


# ---------------------------------------------------------------------------
# fh_history (uses Yahoo chart API via requests.get)
# ---------------------------------------------------------------------------

FAKE_DF = pd.DataFrame(
    {"Close": [180.0, 182.0], "High": [183.0, 184.0],
     "Low": [179.0, 181.0], "Open": [180.0, 181.0], "Volume": [1e6, 1.1e6]},
    index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
)


def _fake_chart_response():
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"chart": {"result": [{
        "timestamp": [int(t.timestamp()) for t in FAKE_DF.index],
        "indicators": {
            "quote": [{
                "open": list(FAKE_DF["Open"]), "high": list(FAKE_DF["High"]),
                "low": list(FAKE_DF["Low"]), "volume": list(FAKE_DF["Volume"]),
            }],
            "adjclose": [{"adjclose": list(FAKE_DF["Close"])}],
        },
    }]}}
    return resp


def test_fh_history_caches_on_first_call():
    _clear_cache()
    with patch("app.tools.requests.get", return_value=_fake_chart_response()) as mock_dl:
        df = fh_history("AAPL", "1y")
    assert not df.empty
    assert cache_utils.has("_fh_history_AAPL_1y"), "history must be stored in cache"


def test_fh_history_second_call_skips_network():
    _clear_cache()
    with patch("app.tools.requests.get", return_value=_fake_chart_response()) as mock_dl:
        fh_history("AAPL", "1y")   # first — hits network
        fh_history("AAPL", "1y")   # second — must use cache
        assert mock_dl.call_count == 1, (
            f"requests.get called {mock_dl.call_count} times; expected 1"
        )


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [
        test_fh_info_caches_on_first_call,
        test_fh_info_second_call_skips_network,
        test_fh_info_moderator_prefetch_warms_tool_cache,
        test_fh_history_caches_on_first_call,
        test_fh_history_second_call_skips_network,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
        except Exception as e:
            print(f"  FAIL  {t.__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(failed)
