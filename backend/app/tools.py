import os
import logging
import datetime
import time
import threading
import requests
import yfinance as yf
import pandas as pd
import ta
from langchain_core.tools import tool
from . import cache_utils, markets
from .redact import redact

logger = logging.getLogger(__name__)

_yf_lock = threading.Lock()  # serialize yfinance network calls across threads

FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
_FINNHUB_BASE = "https://finnhub.io/api/v1"

# ===== NEWSAPI SETUP =====
try:
    from newsapi import NewsApiClient
    _newsapi_client = None

    def get_newsapi():
        global _newsapi_client
        if _newsapi_client is None:
            key = os.getenv("NEWS_API_KEY")
            if key and key != "your_newsapi_key_here":
                _newsapi_client = NewsApiClient(api_key=key)
        return _newsapi_client
except ImportError:
    def get_newsapi():
        return None


# ===== FINNHUB HELPERS =====

class _ProviderAuthError(Exception):
    """Sağlayıcı anahtarı geçersiz/yetkisiz (401/403)."""


def fh_get(path: str, params: dict) -> dict | list:
    """Single Finnhub REST call with retry on 429."""
    params = {**params, "token": FINNHUB_KEY}
    url = f"{_FINNHUB_BASE}{path}"
    last_err = None
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=10)
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code in (401, 403):
                # Geçersiz/yetkisiz anahtar — tekrar denemek anlamsız
                logger.warning("provider_auth_error status=%s path=%s", r.status_code, path)
                raise _ProviderAuthError(f"Yetkisiz sağlayıcı anahtarı (HTTP {r.status_code})")
            r.raise_for_status()
            return r.json()
        except _ProviderAuthError:
            raise
        except Exception as e:
            last_err = e
            if attempt < 3:
                time.sleep(3 * (attempt + 1))
    if last_err:
        raise last_err
    return {}


def _yf_quote_summary(ticker: str) -> dict:
    """Yahoo Finance quoteSummary — used for BIST (.IS) tickers Finnhub doesn't cover."""
    try:
        r = requests.get(
            f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{ticker}",
            params={"modules": "financialData,defaultKeyStatistics,summaryDetail,assetProfile,recommendationTrend"},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=15,
        )
        r.raise_for_status()
        res = r.json()["quoteSummary"]["result"][0]
        fd = res.get("financialData", {})
        ks = res.get("defaultKeyStatistics", {})
        sd = res.get("summaryDetail", {})
        ap = res.get("assetProfile", {})
        trend = res.get("recommendationTrend", {}).get("trend", [{}])
        rec = trend[0] if trend else {}

        def raw(v):
            return v.get("raw") if isinstance(v, dict) else v

        buy = rec.get("strongBuy", 0) + rec.get("buy", 0)
        sell = rec.get("strongSell", 0) + rec.get("sell", 0)
        hold = rec.get("hold", 0)
        total = buy + sell + hold
        rec_key = ("buy" if buy / total > 0.6 else "sell" if sell / total > 0.6 else "hold") if total else "none"

        return {
            "symbol": ticker, "shortName": ap.get("longName", ticker),
            "quoteType": "EQUITY", "regularMarketPrice": raw(fd.get("currentPrice")),
            "revenueGrowth": raw(fd.get("revenueGrowth")),
            "earningsGrowth": raw(fd.get("earningsGrowth")),
            "grossMargins": raw(fd.get("grossMargins")),
            "operatingMargins": raw(fd.get("operatingMargins")),
            "returnOnEquity": raw(fd.get("returnOnEquity")),
            "targetMeanPrice": raw(fd.get("targetMeanPrice")),
            "numberOfAnalystOpinions": raw(fd.get("numberOfAnalystOpinions")) or 0,
            "recommendationKey": rec_key,
            "trailingPE": raw(ks.get("trailingPE")),
            "priceToBook": raw(ks.get("priceToBook")),
            "priceToSalesTrailing12Months": raw(ks.get("priceToSalesTrailing12Months")),
            "dividendYield": raw(sd.get("dividendYield")),
            "sector": ap.get("sector", "Unknown"),
            "industry": ap.get("industry", "Unknown"),
            "beta": raw(ks.get("beta")) or 1.0,
            "marketCap": raw(ks.get("marketCap")),
            "debtToEquity": raw(fd.get("debtToEquity")),
            "currentRatio": raw(fd.get("currentRatio")),
            "quickRatio": raw(fd.get("quickRatio")),
            "freeCashflow": raw(fd.get("freeCashflow")),
        }
    except Exception:
        return {}


def _safe_fh(path: str, params: dict, errors: list | None = None) -> dict | list:
    """Endpoint hatasını yutmaz; `errors` listesine kaydeder."""
    try:
        return fh_get(path, params)
    except _ProviderAuthError:
        if errors is not None:
            errors.append(f"auth:{path}")
        return {}
    except Exception as e:
        logger.warning("fh_get_failed path=%s err=%s", path, redact(e))
        if errors is not None:
            errors.append(redact(f"{path}:{e}"))
        return {}


def _pct(v):
    """Finnhub yüzde verir (18.5); katman kesir bekler (0.185). Eksik → None."""
    return None if v is None else float(v) / 100


def _ratio_to_pct(v):
    return None if v is None else float(v) * 100


def fh_info(ticker: str, market: str | None = None, errors: list | None = None) -> dict:
    """Aggregate provider endpoints into a flat dict compatible with the tool layer.

    `errors` verilirse sağlayıcı hataları buraya eklenir (M3).
    """
    cache_key = f"_fh_info_{ticker}"
    if cache_utils.has(cache_key):
        return cache_utils.get(cache_key)

    # BIST yfinance üzerinden; Finnhub ücretsiz katman .IS kapsamıyor.
    is_bist = market == markets.BIST or (
        market is None and ticker.upper().endswith(markets.BIST_SUFFIX)
    )
    if is_bist:
        info = _yf_quote_summary(ticker)
        if info:
            cache_utils.set(cache_key, info, ttl=300)
        else:
            # M8: kısa süreli negatif cache — 4 ajan aynı başarısız isteği tekrarlamasın
            cache_utils.set(cache_key, {}, ttl=60)
            if errors is not None:
                errors.append("yfinance:quoteSummary_unavailable")
        return info

    profile = _safe_fh("/stock/profile2", {"symbol": ticker}, errors)
    metrics_resp = _safe_fh("/stock/metric", {"symbol": ticker, "metric": "all"}, errors)
    metrics = metrics_resp.get("metric", {}) if isinstance(metrics_resp, dict) else {}
    pt = _safe_fh("/stock/price-target", {"symbol": ticker}, errors)
    recs = _safe_fh("/stock/recommendation", {"symbol": ticker}, errors)
    quote = _safe_fh("/quote", {"symbol": ticker}, errors)

    latest_rec = recs[0] if isinstance(recs, list) and recs else {}
    rec_key = "none"
    num_analysts = 0
    if latest_rec:
        buy = latest_rec.get("buy", 0) + latest_rec.get("strongBuy", 0)
        sell = latest_rec.get("sell", 0) + latest_rec.get("strongSell", 0)
        hold = latest_rec.get("hold", 0)
        num_analysts = buy + sell + hold
        if num_analysts:
            if buy / num_analysts > 0.6:
                rec_key = "buy"
            elif sell / num_analysts > 0.6:
                rec_key = "sell"
            else:
                rec_key = "hold"

    info = {
        "symbol": profile.get("ticker", ticker),
        "shortName": profile.get("name", ""),
        "quoteType": "EQUITY" if profile.get("ticker") else "",
        "regularMarketPrice": quote.get("c") if isinstance(quote, dict) else None,
        # Growth
        "revenueGrowth": _pct(metrics.get("revenueGrowthTTMYoy")),
        "earningsGrowth": _pct(metrics.get("epsGrowthTTMYoy")),
        "grossMargins": _pct(metrics.get("grossMarginTTM")),
        "operatingMargins": _pct(metrics.get("operatingMarginTTM")),
        "returnOnEquity": _pct(metrics.get("roeTTM")),
        # Analyst
        "targetMeanPrice": pt.get("targetMean") if isinstance(pt, dict) else None,
        "numberOfAnalystOpinions": num_analysts,
        "recommendationKey": rec_key,
        # Valuation
        "trailingPE": metrics.get("peTTM"),
        "priceToBook": metrics.get("pbAnnual"),
        "priceToSalesTrailing12Months": metrics.get("psTTM"),
        "dividendYield": _pct(metrics.get("dividendYieldIndicatedAnnual")),
        # Sector / profile
        "sector": profile.get("finnhubIndustry", "Unknown"),
        "industry": profile.get("finnhubIndustry", "Unknown"),
        "beta": metrics.get("beta", 1.0),
        "marketCap": (profile.get("marketCapitalization") or 0) * 1e6,
        # Balance sheet
        # Finnhub oran verir (0.05); Yahoo ile aynı birim için yüzdeye çevrilir (5.0)
        "debtToEquity": _ratio_to_pct(metrics.get("totalDebt/totalEquityAnnual")),
        "currentRatio": metrics.get("currentRatioAnnual"),
        "quickRatio": metrics.get("quickRatioAnnual"),
        "freeCashflow": (metrics.get("freeCashFlowTTM") or 0) * 1e6,
    }

    cache_utils.set(cache_key, info, ttl=300)
    return info


def _as_of_from_epoch(ts) -> str | None:
    try:
        return datetime.datetime.utcfromtimestamp(int(ts)).isoformat() + "Z"
    except (TypeError, ValueError, OSError):
        return None


def quote_for_market(ticker: str, market: str | None = None) -> dict:
    """Piyasaya uygun sağlayıcıdan fiyat; fallback meta verisiyle."""
    if market is None:
        market = markets.market_of(ticker)
    if market == markets.BIST:
        info = fh_info(ticker, market=markets.BIST)
        price = info.get("regularMarketPrice")
        if price is not None:
            return {
                "c": price, "h": None, "l": None, "o": None, "pc": None,
                "symbol": ticker, "market": markets.BIST,
                "last_close": None, "is_fallback": False,
                "source": "yfinance-quote-summary", "as_of": None,
            }
        # quoteSummary engelliyse son kapanışı fallback olarak ver — canlı gibi sunma
        last_close = None
        as_of = None
        try:
            df = fh_history(ticker, "3mo")
            if df is not None and not df.empty:
                last_close = float(df["Close"].iloc[-1])
                as_of = str(df.index[-1].date())
        except Exception:
            last_close = None
        return {
            "c": None,
            "h": None, "l": None, "o": None, "pc": None,
            "symbol": ticker, "market": markets.BIST,
            "last_close": last_close,
            "is_fallback": last_close is not None,
            "source": "yfinance-history" if last_close is not None else None,
            "as_of": as_of,
        }
    try:
        data = fh_get("/quote", {"symbol": ticker})
    except Exception as e:
        # Finnhub yetkisiz/erişilemez — 500 yerine son kapanışa düş
        logger.warning("finnhub_quote_failed ticker=%s err=%s", ticker, type(e).__name__)
        last_close = None
        as_of = None
        try:
            df = fh_history(ticker, "3mo")
            if df is not None and not df.empty:
                last_close = float(df["Close"].iloc[-1])
                as_of = str(df.index[-1].date())
        except Exception:
            last_close = None
        return {
            "c": None, "h": None, "l": None, "o": None, "pc": None,
            "symbol": ticker, "market": markets.NASDAQ,
            "last_close": last_close,
            "is_fallback": last_close is not None,
            "source": "yfinance-history" if last_close is not None else None,
            "as_of": as_of,
        }
    if isinstance(data, dict):
        data.setdefault("market", markets.NASDAQ)
        data.setdefault("last_close", None)
        data.setdefault("is_fallback", False)
        data.setdefault("source", "finnhub")
        data.setdefault("as_of", _as_of_from_epoch(data.get("t")))
    return data


def fh_history(ticker: str, period: str = "1y") -> pd.DataFrame:
    """Fetch daily OHLCV via Yahoo Finance chart API with browser headers."""
    cache_key = f"_fh_history_{ticker}_{period}"
    if cache_utils.has(cache_key):
        return cache_utils.get(cache_key)
    with _yf_lock:
        if cache_utils.has(cache_key):
            return cache_utils.get(cache_key)
        period_map = {"3mo": "3mo", "6mo": "6mo", "1y": "1y", "2y": "2y"}
        for attempt in range(3):
            try:
                r = requests.get(
                    f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                    params={"range": period_map.get(period, "1y"), "interval": "1d", "includeAdjustedClose": "true"},
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                    timeout=15,
                )
                r.raise_for_status()
                res = r.json()["chart"]["result"][0]
                q = res["indicators"]["quote"][0]
                adj = res["indicators"]["adjclose"][0]["adjclose"]
                df = pd.DataFrame({
                    "Open": q["open"], "High": q["high"], "Low": q["low"],
                    "Close": adj, "Volume": q["volume"],
                }, index=pd.to_datetime(res["timestamp"], unit="s")).dropna()
                if not df.empty:
                    cache_utils.set(cache_key, df, ttl=300)
                    return df
            except Exception:
                if attempt < 2:
                    time.sleep(4 * (attempt + 1))
    return pd.DataFrame()


# ===== HELPERS =====

def sentiment_score(item: dict) -> float:
    title = (item.get("title") or item.get("headline") or "").lower()
    if any(w in title for w in ["up", "growth", "beat", "high", "positive", "buy", "surge", "record", "profit", "rally"]):
        return 0.8
    if any(w in title for w in ["down", "miss", "low", "negative", "sell", "drop", "plunge", "loss", "warning", "fraud", "sue"]):
        return -0.8
    return 0.1


def fetch_news(ticker: str, positive: bool) -> list:
    results = []
    is_bist = ticker.upper().endswith(markets.BIST_SUFFIX)
    # BIST sembolünde .IS uzantısı haber aramasında kullanılmaz
    query = ticker[:-len(markets.BIST_SUFFIX)] if is_bist else ticker
    # Try NewsAPI first
    newsapi = get_newsapi()
    if newsapi:
        try:
            data = newsapi.get_everything(q=query, language="en", sort_by="publishedAt", page_size=10)
            items = data.get("articles", [])
            results = [a for a in items if (sentiment_score(a) > 0) == positive][:5]
        except Exception:
            pass

    # Fallback to Finnhub company news (BIST kapsanmaz)
    if not results and not is_bist:
        try:
            to_date = datetime.date.today().isoformat()
            from_date = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
            raw = fh_get("/company-news", {"symbol": ticker, "from": from_date, "to": to_date})
            if isinstance(raw, list):
                results = [n for n in raw if (sentiment_score(n) > 0) == positive][:5]
        except Exception:
            pass

    return results or [{"info": "Haber bulunamadı"}]


def get_sector_median_pe(sector: str) -> float:
    sector_pe = {
        "Technology": 28.0, "Healthcare": 22.0, "Finance": 14.0,
        "Energy": 12.0, "Consumer Cyclical": 18.0, "Industrials": 20.0,
    }
    return sector_pe.get(sector, 20.0)


# ===== BULL TOOLS =====

@tool
def get_growth_metrics(ticker: str) -> dict:
    """Revenue/earnings büyümesi, marjlar ve ROE verisi."""
    key = f"growth_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        info = fh_info(ticker)
        result = {
            "revenue_growth_yoy": info.get("revenueGrowth"),
            "earnings_growth_yoy": info.get("earningsGrowth"),
            "gross_margin": info.get("grossMargins"),
            "operating_margin": info.get("operatingMargins"),
            "roe": info.get("returnOnEquity"),
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


@tool
def get_analyst_consensus(ticker: str) -> dict:
    """Analist hedef fiyatları ve tavsiye notu."""
    key = f"analyst_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        info = fh_info(ticker)
        result = {
            "target_price": info.get("targetMeanPrice"),
            "number_of_analysts": info.get("numberOfAnalystOpinions", 0),
            "recommendation_key": info.get("recommendationKey", "none"),
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


@tool
def get_positive_catalysts(ticker: str) -> list:
    """Son dönem olumlu haberler ve katalizörler."""
    key = f"pos_catalysts_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        result = fetch_news(ticker, positive=True)
    except Exception as e:
        result = [{"error": str(e)}]
    cache_utils.set(key, result, ttl=300)
    return result


# ===== BEAR TOOLS =====

@tool
def get_balance_sheet_risks(ticker: str) -> dict:
    """Borç/öz sermaye, cari oran, FCF ve bilanço riskleri."""
    key = f"balance_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        info = fh_info(ticker)
        result = {
            "debt_to_equity_pct": info.get("debtToEquity"),  # yüzde: 5.4 = %5.4 (0.054x)
            "current_ratio": info.get("currentRatio"),
            "quick_ratio": info.get("quickRatio"),
            "free_cash_flow": info.get("freeCashflow"),
            "long_term_debt": None,
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


@tool
def get_valuation_vs_sector(ticker: str) -> dict:
    """P/E, P/B, P/S vs sektör medyanları."""
    key = f"valuation_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        info = fh_info(ticker)
        sector = info.get("sector", "Unknown")
        result = {
            "pe_ratio": info.get("trailingPE"),
            "pb_ratio": info.get("priceToBook"),
            "ps_ratio": info.get("priceToSalesTrailing12Months"),
            "dividend_yield": info.get("dividendYield"),
            "sector": sector,
            "sector_median_pe": get_sector_median_pe(sector),
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


@tool
def get_recent_red_flags(ticker: str) -> list:
    """Negatif haberler ve risk sinyalleri."""
    key = f"red_flags_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        result = fetch_news(ticker, positive=False)
    except Exception as e:
        result = [{"error": str(e)}]
    cache_utils.set(key, result, ttl=300)
    return result


# ===== TECHNICAL TOOLS =====

@tool
def get_price_data(ticker: str, period: str = "6mo") -> dict:
    """Fiyat verisi, hareketli ortalamalar ve hacim."""
    key = f"price_{ticker}_{period}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        df = fh_history(ticker, period=period)
        if df.empty:
            return {"error": "Veri bulunamadı"}
        result = {
            "current_price": float(df["Close"].iloc[-1]),
            "52w_high": float(df["Close"].max()),
            "52w_low": float(df["Close"].min()),
            "ma_20": float(df["Close"].rolling(20).mean().iloc[-1]) if len(df) >= 20 else None,
            "ma_50": float(df["Close"].rolling(50).mean().iloc[-1]) if len(df) >= 50 else None,
            "ma_200": float(df["Close"].rolling(200).mean().iloc[-1]) if len(df) >= 200 else None,
            "volume_avg_20d": float(df["Volume"].rolling(20).mean().iloc[-1]) if len(df) >= 20 else None,
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


@tool
def compute_technical_indicators(ticker: str) -> dict:
    """RSI, MACD, Bollinger Bands ve ATR."""
    key = f"indicators_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        df = fh_history(ticker, period="1y")
        if df.empty or len(df) < 30:
            return {"error": "Yeterli fiyat verisi yok"}
        result = {
            "rsi_14": float(ta.momentum.rsi(df["Close"], window=14).iloc[-1]),
            "macd": float(ta.trend.macd(df["Close"]).iloc[-1]),
            "macd_signal": float(ta.trend.macd_signal(df["Close"]).iloc[-1]),
            "bb_upper": float(ta.volatility.bollinger_hband(df["Close"]).iloc[-1]),
            "bb_middle": float(ta.volatility.bollinger_mavg(df["Close"]).iloc[-1]),
            "bb_lower": float(ta.volatility.bollinger_lband(df["Close"]).iloc[-1]),
            "atr": float(ta.volatility.average_true_range(df["High"], df["Low"], df["Close"]).iloc[-1]),
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


# ===== MACRO TOOLS =====

@tool
def get_macro_indicators() -> dict:
    """Fed funds rate, CPI, 10Y tahvil faizi, işsizlik."""
    key = "macro_indicators"
    if cache_utils.has(key):
        return cache_utils.get(key)
    from fredapi import Fred
    fred_key = os.getenv("FRED_API_KEY")
    if not fred_key or fred_key == "your_fred_api_key_here":
        return cache_utils.get_cached_macro_fallback()
    try:
        fred = Fred(api_key=fred_key)
        result = {
            "fed_funds_rate": float(fred.get_series("FEDFUNDS").iloc[-1]),
            "cpi_yoy": float(fred.get_series("CPIAUCSL").pct_change(12).iloc[-1] * 100),
            "10y_yield": float(fred.get_series("DGS10").iloc[-1]),
            "unemployment_rate": float(fred.get_series("UNRATE").iloc[-1]),
        }
    except Exception:
        result = cache_utils.get_cached_macro_fallback()
    cache_utils.set(key, result, ttl=300)
    return result


@tool
def get_sector_context(ticker: str) -> dict:
    """Sektör bilgisi ve beta katsayısı."""
    key = f"sector_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        info = fh_info(ticker)
        result = {
            "sector": info.get("sector", "Unknown"),
            "industry": info.get("industry", "Unknown"),
            "beta": info.get("beta", 1.0),
            "market_cap": info.get("marketCap"),
        }
    except Exception as e:
        result = {"error": str(e)}
    cache_utils.set(key, result, ttl=300)
    return result


# ===== MANIPULATION DETECTOR =====

def check_manipulation(ticker: str) -> dict:
    """Pump&dump, anormal hacim ve fiyat manipülasyon sinyalleri."""
    key = f"manipulation_{ticker}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        df = fh_history(ticker, "3mo")
        if df.empty or len(df) < 20:
            return {"risk_score": 0, "risk_level": "BİLİNMİYOR", "flags": [], "error": "Yeterli veri yok"}

        avg_vol = float(df["Volume"].rolling(20).mean().iloc[-1])
        cur_vol = float(df["Volume"].iloc[-1])
        vol_ratio = cur_vol / avg_vol if avg_vol > 0 else 1.0

        price_1d = float((df["Close"].iloc[-1] - df["Close"].iloc[-2]) / df["Close"].iloc[-2] * 100)
        price_5d = float((df["Close"].iloc[-1] - df["Close"].iloc[-5]) / df["Close"].iloc[-5] * 100)
        volatility_20d = float(df["Close"].pct_change().rolling(20).std().iloc[-1] * 100)

        flags = []
        score = 0

        if vol_ratio > 5:
            flags.append(f"Aşırı hacim artışı: normal hacmin {vol_ratio:.1f}x üzerinde")
            score += 35
        elif vol_ratio > 3:
            flags.append(f"Yüksek hacim: normal hacmin {vol_ratio:.1f}x üzerinde")
            score += 20

        if price_5d > 20:
            flags.append(f"5 günde %{price_5d:.1f} fiyat artışı — hızlı yükseliş")
            score += 25
        if price_1d > 10:
            flags.append(f"Tek günde %{price_1d:.1f} artış")
            score += 20

        if vol_ratio > 3 and price_5d > 15:
            flags.append("Eşzamanlı hacim+fiyat anomalisi — pump riski yüksek")
            score += 20

        if volatility_20d > 5:
            flags.append(f"Yüksek volatilite: %{volatility_20d:.1f} (20g std)")
            score += 10

        score = min(score, 100)
        risk_level = "YÜKSEK" if score >= 60 else "ORTA" if score >= 30 else "DÜŞÜK"

        result = {
            "risk_score": score,
            "risk_level": risk_level,
            "volume_spike_ratio": round(vol_ratio, 2),
            "price_change_1d_pct": round(price_1d, 2),
            "price_change_5d_pct": round(price_5d, 2),
            "volatility_20d_pct": round(volatility_20d, 2),
            "flags": flags,
        }
    except Exception as e:
        result = {"risk_score": 0, "risk_level": "BİLİNMİYOR", "flags": [], "error": str(e)}

    cache_utils.set(key, result, ttl=300)
    return result


# ===== TOOL SETS =====
bull_tools = [get_growth_metrics, get_analyst_consensus, get_positive_catalysts]
bear_tools = [get_balance_sheet_risks, get_valuation_vs_sector, get_recent_red_flags]
technical_tools = [get_price_data, compute_technical_indicators]
macro_tools = [get_macro_indicators, get_sector_context]
