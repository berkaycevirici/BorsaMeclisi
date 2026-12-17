"""Merkezi finansal veri katmanı (Market Data Orchestrator).

Tek bir analiz boyunca (snapshot) dört ajan aynı fiyat/profil/haber/makro
verisini kullanır. Sağlayıcı istekleri tek sefer yapılır, sonuç normalize
edilir; kaynak, zaman damgası, fallback/eksik/eskimiş bilgisi korunur.
"""

import os
import time
import uuid
import asyncio
import logging
import datetime
from concurrent.futures import ThreadPoolExecutor

import ta

from . import tools, providers, markets, cache_utils
from .redact import redact

logger = logging.getLogger(__name__)

# Analiz dışı amaçlarla aynı sembol kısa süre içinde tekrar sorulursa
# snapshot yeniden kullanılır.
_TTL_SNAPSHOT = float(os.getenv("MARKET_SNAPSHOT_TTL", "60"))

_snapshot_cache: dict[str, tuple[float, dict]] = {}
_locks: dict[str, asyncio.Lock] = {}


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _iso_now() -> str:
    return _now().isoformat()


def _parse_date(value):
    if not value:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    try:
        return datetime.date.fromisoformat(text[:10])
    except ValueError:
        return None


def _days_old(value) -> int | None:
    d = _parse_date(value)
    if d is None:
        return None
    return (_now().date() - d).days


def _safe(fn, errors: list, label: str, default=None):
    try:
        return fn()
    except Exception as e:
        errors.append(redact(f"{label}:{e}"))
        logger.warning("snapshot_section_failed %s: %s", label, redact(e))
        return default


# Veri türüne göre TTL (saniye). Geçici hatalar burada cache'lenmez.
TTL_NEWS = int(os.getenv("TTL_NEWS", "300"))
TTL_FRED = int(os.getenv("TTL_MACRO", "3600"))
TTL_FILINGS = int(os.getenv("TTL_FILINGS", "600"))
TTL_NEGATIVE = int(os.getenv("TTL_PROVIDER_NEGATIVE", "60"))


def _cached_section(key: str, ttl: int, fn, errors: list, label: str, negative_ttl: int = 0):
    """Başarılı/fallback sonuçları cache'ler; hataları uzun süre saklamaz."""
    if cache_utils.has(key):
        return cache_utils.get(key)
    result = _safe(fn, errors, label, None)
    if result is None:
        if negative_ttl:
            cache_utils.set(key, {"available": False, "source": label,
                                  "errors": ["cooldown"], "items": [],
                                  "as_of": None, "is_fallback": False},
                            ttl=negative_ttl)
        return {}
    if result.get("available") or result.get("is_fallback"):
        cache_utils.set(key, result, ttl=ttl)
    elif negative_ttl:
        cache_utils.set(key, result, ttl=negative_ttl)
    return result


def _derive_technical(df) -> tuple[dict, dict]:
    if df is None or getattr(df, "empty", True):
        return {"error": "Veri bulunamadı"}, {"error": "Yeterli fiyat verisi yok"}
    close = df["Close"]
    price_data = {
        "current_price": float(close.iloc[-1]),
        "as_of": str(df.index[-1].date()),
        "source": "yfinance-history",
        "is_fallback": True,  # geçmiş kapanış, canlı fiyat değil
        "52w_high": float(close.max()),
        "52w_low": float(close.min()),
        "ma_20": float(close.rolling(20).mean().iloc[-1]) if len(df) >= 20 else None,
        "ma_50": float(close.rolling(50).mean().iloc[-1]) if len(df) >= 50 else None,
        "ma_200": float(close.rolling(200).mean().iloc[-1]) if len(df) >= 200 else None,
        "volume_avg_20d": float(df["Volume"].rolling(20).mean().iloc[-1]) if len(df) >= 20 else None,
    }
    if len(df) < 30:
        return price_data, {"error": "Yeterli fiyat verisi yok"}
    try:
        indicators = {
            "as_of": str(df.index[-1].date()),
            "source": "yfinance-history",
            "rsi_14": float(ta.momentum.rsi(close, window=14).iloc[-1]),
            "macd": float(ta.trend.macd(close).iloc[-1]),
            "macd_signal": float(ta.trend.macd_signal(close).iloc[-1]),
            "bb_upper": float(ta.volatility.bollinger_hband(close).iloc[-1]),
            "bb_middle": float(ta.volatility.bollinger_mavg(close).iloc[-1]),
            "bb_lower": float(ta.volatility.bollinger_lband(close).iloc[-1]),
            "atr": float(ta.volatility.average_true_range(
                df["High"], df["Low"], close).iloc[-1]),
        }
    except Exception as e:
        indicators = {"error": str(e)}
    return price_data, indicators


def _news_split(news: dict) -> tuple[list, list]:
    pos, neg = [], []
    for item in news.get("items", []):
        score = tools.sentiment_score(item)
        (pos if score > 0 else neg).append(item)
    return pos[:5], neg[:5]


def _profile_tool_outputs(profile: dict) -> dict:
    sector = profile.get("sector", "Unknown")
    return {
        "get_growth_metrics": {
            "revenue_growth_yoy": profile.get("revenueGrowth"),
            "earnings_growth_yoy": profile.get("earningsGrowth"),
            "gross_margin": profile.get("grossMargins"),
            "operating_margin": profile.get("operatingMargins"),
            "roe": profile.get("returnOnEquity"),
        },
        "get_analyst_consensus": {
            "target_price": profile.get("targetMeanPrice"),
            "number_of_analysts": profile.get("numberOfAnalystOpinions", 0),
            "recommendation_key": profile.get("recommendationKey", "none"),
        },
        "get_balance_sheet_risks": {
            "debt_to_equity_pct": profile.get("debtToEquity"),  # yüzde: 5.4 = %5.4 (0.054x)
            "current_ratio": profile.get("currentRatio"),
            "quick_ratio": profile.get("quickRatio"),
            "free_cash_flow": profile.get("freeCashflow"),
            "long_term_debt": None,
        },
        "get_valuation_vs_sector": {
            "pe_ratio": profile.get("trailingPE"),
            "pb_ratio": profile.get("priceToBook"),
            "ps_ratio": profile.get("priceToSalesTrailing12Months"),
            "dividend_yield": profile.get("dividendYield"),
            "sector": sector,
            "sector_median_pe": tools.get_sector_median_pe(sector),
        },
        "get_sector_context": {
            "sector": sector,
            "industry": profile.get("industry", "Unknown"),
            "beta": profile.get("beta", 1.0),
            "market_cap": profile.get("marketCap"),
        },
    }


def _build_snapshot_sync(symbol: str, market: str) -> dict:
    fetched_at = _iso_now()
    errors: list[str] = []
    missing: list[str] = []
    stale_warnings: list[str] = []
    currency = "TRY" if market == markets.BIST else "USD"

    # Sağlayıcı bölümlerini paralel topla (ilk gecikmeyi kısaltır).
    profile_errors: list[str] = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        f_hist = ex.submit(
            lambda: _safe(lambda: tools.fh_history(symbol, "1y"), errors, "history", None))
        f_profile = ex.submit(
            lambda: _safe(lambda: tools.fh_info(symbol, market, profile_errors),
                          errors, "profile", {}))
        f_news = ex.submit(
            lambda: _cached_section(
                f"snapshot_news_{market}_{symbol}", TTL_NEWS,
                lambda: providers.get_news(symbol, market, None),
                errors, "news", TTL_NEGATIVE))
        f_fred = ex.submit(
            lambda: _cached_section(
                "snapshot_fred_macro", TTL_FRED, providers.get_fred_macro,
                errors, "fred", TTL_NEGATIVE))
        f_filings = ex.submit(
            lambda: _cached_section(
                f"snapshot_filings_{market}_{symbol}", TTL_FILINGS,
                (lambda: providers.get_sec_filings(symbol)) if market == markets.NASDAQ
                else (lambda: providers.get_kap_filings(symbol)),
                errors, "filings", TTL_NEGATIVE))
        f_evds = None
        if market == markets.BIST:
            f_evds = ex.submit(
                lambda: _cached_section(
                    "snapshot_evds_macro", TTL_FRED, providers.get_evds_macro,
                    errors, "evds", TTL_NEGATIVE))
        f_quote = None
        if market == markets.NASDAQ:
            f_quote = ex.submit(
                lambda: _safe(lambda: tools.quote_for_market(symbol, market),
                              errors, "quote", {}))
        f_fcf = None
        if market == markets.NASDAQ:
            f_fcf = ex.submit(
                lambda: _safe(lambda: providers.get_sec_free_cash_flow(symbol),
                              errors, "fcf", {}))

        df = f_hist.result()
        profile = f_profile.result() or {}
        fcf = f_fcf.result() if f_fcf else {}
        news = f_news.result() or {}
        fred = f_fred.result() or {}
        filings = f_filings.result() or {}
        local_macro = f_evds.result() if f_evds else None
        if f_quote is not None:
            quote = f_quote.result() or {}
        else:
            quote = _safe(lambda: tools.quote_for_market(symbol, market),
                          errors, "quote", {}) or {}

    errors.extend(profile_errors)
    financial_metrics = None
    if market == markets.NASDAQ:
        if fcf.get("available"):
            # Finnhub ücretsiz metrikte FCF yok; gerçek değeri SEC 10-K'dan al.
            profile = dict(profile)
            profile["freeCashflow"] = fcf["value"]
            financial_metrics = {
                "free_cash_flow": fcf["value"],
                "operating_cash_flow": fcf.get("operating_cash_flow"),
                "capex": fcf.get("capex"),
                "currency": fcf.get("currency", "USD"),
                "as_of": fcf.get("as_of"),
                "filed_at": fcf.get("filed_at"),
                "source": "SEC EDGAR XBRL",
                "method": "10-K işletme nakit akışı − capex",
                "concepts": fcf.get("concepts", []),
                "is_fallback": False,
            }
        else:
            financial_metrics = {
                "free_cash_flow": None,
                "currency": "USD",
                "as_of": None,
                "source": "SEC EDGAR XBRL",
                "reason": fcf.get("reason") or "FCF verisi alınamadı.",
                "is_fallback": False,
            }
            missing.append("free_cash_flow")

    profile_partial = bool(profile_errors) or not profile
    if not profile:
        missing.append("company_profile")

    if quote.get("c") is None:
        missing.append("live_price")
    quote_stale = bool(quote.get("is_fallback"))
    if quote_stale:
        stale_warnings.append("Fiyat canlı değil; son kapanış kullanılıyor.")

    history_last = str(df.index[-1].date()) if df is not None and not getattr(df, "empty", True) else None
    history_stale = False
    if history_last:
        age = _days_old(history_last)
        if age is not None and age > 4:
            history_stale = True
            stale_warnings.append(f"Fiyat geçmişi {age} gün önce güncellendi.")
    else:
        missing.append("price_history")

    price_data, indicators = _derive_technical(df)
    if "error" in price_data and "price_history" not in missing:
        missing.append("technical_data")

    news_items = news.get("items", [])
    if not news_items:
        missing.append("news")
    news_stale = False
    age = _days_old(news.get("as_of"))
    if age is not None and age > 7:
        news_stale = True
        stale_warnings.append(f"Haberler {age} gün önce yayınlandı.")
    pos, neg = _news_split(news)

    if not fred.get("available"):
        missing.append("macro")
    if fred.get("is_fallback"):
        stale_warnings.append("Makro veriler statik fallback; güncel değildir.")
    macro_values = fred.get("values") or {}
    if market == markets.BIST and (not local_macro or not local_macro.get("available")):
        missing.append("turkey_macro")

    if not filings.get("available"):
        missing.append("filings")

    tool_outputs = _profile_tool_outputs(profile)
    tool_outputs.update({
        "get_positive_catalysts": pos or [{"info": "Haber bulunamadı"}],
        "get_recent_red_flags": neg or [{"info": "Haber bulunamadı"}],
        "get_price_data": price_data,
        "compute_technical_indicators": indicators,
        "get_macro_indicators": {
            "values": macro_values,
            "source": fred.get("source"),
            "as_of": fred.get("as_of"),
            "observations": fred.get("observations", {}),
            "is_fallback": fred.get("is_fallback", False),
        },
    })

    sources = set()
    if quote.get("source"):
        sources.add(quote["source"])
    if history_last:
        sources.add("yfinance-history")
    if profile:
        sources.add("finnhub" if market == markets.NASDAQ else "yfinance")
    news_src = news.get("source")
    if isinstance(news_src, str):
        sources.add(news_src)
    elif news_src:
        sources.update(s for s in news_src if s)
    if fred.get("available"):
        sources.add(fred.get("source"))
    if local_macro and local_macro.get("available"):
        sources.add(local_macro.get("source"))
    if filings.get("available"):
        sources.add(filings.get("source"))
    if financial_metrics and financial_metrics.get("free_cash_flow") is not None:
        sources.add("SEC EDGAR XBRL")

    data_quality = {
        "snapshot_id": str(uuid.uuid4()),
        "symbol": symbol,
        "market": market,
        "currency": currency,
        "fetched_at": fetched_at,
        "sources": sorted(s for s in sources if s),
        "last_updated": {
            "quote": quote.get("as_of"),
            "history": history_last,
            "profile": None,
            "news": news.get("as_of"),
            "macro": fred.get("as_of"),
            "filings": filings.get("as_of"),
        },
        "price": {
            "value": quote.get("c"),
            "last_close": quote.get("last_close"),
            "kind": "live" if quote.get("c") is not None else (
                "last_close" if quote.get("last_close") is not None else None
            ),
            "is_fallback": bool(quote.get("is_fallback")),
            "is_stale": quote_stale,
            "source": quote.get("source"),
            "as_of": quote.get("as_of"),
            "currency": currency,
        },
        "missing_fields": sorted(set(missing)),
        "fallback_used": bool(quote.get("is_fallback") or fred.get("is_fallback")),
        "stale_warnings": stale_warnings,
        "errors": errors,
    }

    return {
        "snapshot_id": data_quality["snapshot_id"],
        "symbol": symbol,
        "market": market,
        "currency": currency,
        "fetched_at": fetched_at,
        "financial_metrics": financial_metrics,
        "quote": quote,
        "history": {
            "rows": 0 if df is None else len(df),
            "last_date": history_last,
            "source": "yfinance-history",
            "is_stale": history_stale,
            "partial": history_last is None,
        },
        "profile": {
            "available": bool(profile),
            "partial": profile_partial,
            "source": "finnhub" if market == markets.NASDAQ else "yfinance",
            "errors": profile_errors,
            "data": profile,
        },
        "news": {
            "available": bool(news_items),
            "source": news.get("source"),
            "as_of": news.get("as_of"),
            "is_stale": news_stale,
            "positive": pos,
            "negative": neg,
            "errors": news.get("errors", []),
        },
        "macro": {"global": fred, "local": local_macro},
        "filings": filings,
        "tool_outputs": tool_outputs,
        "data_quality": data_quality,
    }


def build_snapshot_sync(symbol: str, market: str) -> dict:
    return _build_snapshot_sync(symbol, market)


def clear_cache() -> None:
    _snapshot_cache.clear()


def _lock_for(key: str) -> asyncio.Lock:
    lock = _locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _locks[key] = lock
    return lock


async def get_snapshot_async(symbol: str, market: str) -> dict:
    """Aynı sembol için eşzamanlı çağrıları birleştirir (request coalescing)."""
    key = f"{market}:{symbol}"
    cached = _snapshot_cache.get(key)
    if cached and (time.monotonic() - cached[0]) < _TTL_SNAPSHOT:
        return cached[1]

    async with _lock_for(key):
        cached = _snapshot_cache.get(key)
        if cached and (time.monotonic() - cached[0]) < _TTL_SNAPSHOT:
            return cached[1]
        snapshot = await asyncio.to_thread(_build_snapshot_sync, symbol, market)
        _snapshot_cache[key] = (time.monotonic(), snapshot)
        return snapshot
