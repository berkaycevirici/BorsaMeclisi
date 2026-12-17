"""Merkezi piyasa çözümleme.

Desteklenen piyasalar: NASDAQ ve BIST. Kripto desteklenmez.

* Girdi sembolü hangi piyasaya ait, burada belirlenir.
* BIST sembolleri için sağlayıcı gereksinimi (.IS uzantısı) burada uygulanır.
* NASDAQ sembolleri asla .IS ile sorgulanmaz, BIST sembolleri asla süreksiz
  biçimde Finnhub'a gönderilmez.
* Piyasa başına veri sağlayıcısı burada seçilir.
* Piyasa belirlenemezse varsayım yapılmaz; kullanıcıya açık hata döner.
"""

import re
import logging
from dataclasses import dataclass
from typing import Callable, Optional

import requests

from . import cache_utils

logger = logging.getLogger(__name__)

NASDAQ = "NASDAQ"
BIST = "BIST"
SUPPORTED_MARKETS = (NASDAQ, BIST)

# Piyasa -> birincil veri sağlayıcısı
PROVIDERS = {
    NASDAQ: "finnhub",
    BIST: "yfinance",
}

BIST_SUFFIX = ".IS"

# En yaygın kripto sembolleri — yalnızca çift/format kanıtı yokken ve yalnızca
# sağlayıcı erişilemez olduğunda yedek sinyal olarak kullanılır.
_CRYPTO_BASES = frozenset({
    "BTC", "ETH", "USDT", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "DOT",
    "LINK", "MATIC", "LTC", "SHIB", "TRX", "XLM", "ATOM", "UNI", "BCH", "ETC",
    "XMR", "NEAR", "APT", "ARB", "OP", "FIL", "ICP", "HBAR", "VET", "ALGO",
    "SAND", "MANA", "AXS", "FTM", "GALA", "THETA", "EOS", "AAVE", "MKR",
    "GRT", "SNX", "CRV", "COMP", "SUSHI", "YFI", "ZEC", "DASH", "KSM",
    "PEPE", "BONK", "WIF", "TON", "SUI", "SEI", "INJ", "TIA", "JUP",
    "PYTH", "RNDR", "IMX", "STX", "LDO", "ENS", "QNT", "FLOW", "CHZ",
})
_QUOTE_CURRENCIES = ("USDT", "USD", "TRY", "EUR", "BTC", "ETH")

# NASDAQ sembolü: harf ile başlar, harf/rakam, opsiyonel -X / .X
_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9]{0,5}(?:[.\-][A-Z]{1,3})?$")

_BIST_EXCHANGES = {"IST"}
_NASDAQ_EXCHANGES = {"NMS", "NGM", "NCM", "NASDAQ", "NASDAQGS", "NASDAQGM", "NASDAQCM", "NYQ", "ASE"}

_YAHOO_SEARCH = "https://query2.finance.yahoo.com/v1/finance/search"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

_CRYPTO_MSG = (
    "kripto para. Kripto desteklenmiyor; yalnızca NASDAQ ve BIST hisseleri analiz edilir."
)

# Başarılı tespit uzun, "bulunamadı" kısa süre cache'lenir. Geçici sağlayıcı
# hataları (429/timeout/bağlantı) cache'lenmez.
_TTL_FOUND = 86400
_TTL_NOT_FOUND = 300


class UnsupportedSymbolError(ValueError):
    """Sembol desteklenmiyor, piyasası belirlenemedi veya sağlayıcıya ulaşılamadı."""


@dataclass(frozen=True)
class Detection:
    """Yahoo aramasının sonucu."""
    markets: frozenset = frozenset()
    crypto: bool = False
    provider_error: bool = False
    found: bool = False


@dataclass(frozen=True)
class MarketSymbol:
    input: str       # kullanıcının girdiği hali
    market: str      # NASDAQ | BIST
    symbol: str      # sağlayıcıya gidecek kanonik sembol (BIST: THYAO.IS)

    @property
    def provider(self) -> str:
        return PROVIDERS[self.market]


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------


def _looks_like_crypto_pair(raw: str) -> bool:
    """Çift/pair formatındaki kripto sembolleri (BTC-USDT, ETH/USD, BTCTRY)."""
    s = raw.strip().upper()
    if not s:
        return False
    if "/" in s:
        return True
    flat = s.replace("/", "").replace("-", "")
    for quote in _QUOTE_CURRENCIES:
        if flat.endswith(quote) and len(flat) > len(quote):
            base = flat[: -len(quote)]
            if base in _CRYPTO_BASES:
                return True
    return bool(re.match(r"^[A-Z]{2,6}(?:/|-)(?:USD|USDT|TRY|EUR)$", s))


def looks_like_crypto(raw: str) -> bool:
    """Çift formatı veya bilinen kripto tabanı. (Geriye dönük yardımcı.)"""
    s = raw.strip().upper()
    if not s:
        return False
    if s in _CRYPTO_BASES:
        return True
    return _looks_like_crypto_pair(s)


def _query_detection(raw: str) -> Detection:
    try:
        r = requests.get(
            _YAHOO_SEARCH,
            params={"q": raw, "quotesCount": 10, "newsCount": 0},
            headers={"User-Agent": _UA},
            timeout=5,
        )
        r.raise_for_status()
        wanted = {raw.upper(), raw.upper() + BIST_SUFFIX}
        markets: set[str] = set()
        crypto = False
        found = False
        for q in r.json().get("quotes", []):
            qsym = (q.get("symbol") or "").upper()
            if qsym not in wanted:
                continue
            found = True
            if (q.get("quoteType") or "").upper() == "CRYPTOCURRENCY":
                crypto = True
                continue
            ex = (q.get("exchange") or "").upper()
            if ex in _BIST_EXCHANGES:
                markets.add(BIST)
            if ex in _NASDAQ_EXCHANGES:
                markets.add(NASDAQ)
        return Detection(
            markets=frozenset(markets), crypto=crypto, provider_error=False, found=found
        )
    except Exception as e:  # 429 / timeout / bağlantı — geçici hata
        logger.warning("market_detect_failed symbol=%s err=%s", raw, e)
        return Detection(provider_error=True)


_YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"


def _chart_detection(raw: str) -> Optional[Detection]:
    """Arama boş dönerse ikinci kaynak: Yahoo chart meta'sındaki borsa kodu.

    Yahoo search ara sıra boş liste döndürüyor; bu durumda geçerli bir sembol
    'tanınmadı' diye reddedilmesin. NASDAQ ve .IS denemesi yapılır.
    """
    markets: set[str] = set()
    for sym in (raw.upper(), raw.upper() + BIST_SUFFIX):
        try:
            r = requests.get(
                _YAHOO_CHART.format(symbol=sym),
                params={"range": "1d", "interval": "1d"},
                headers={"User-Agent": _UA},
                timeout=5,
            )
            result = (r.json().get("chart") or {}).get("result") or []
        except Exception as e:
            logger.warning("market_chart_detect_failed symbol=%s err=%s", sym, e)
            continue
        if not result:
            continue
        meta = result[0].get("meta") or {}
        if (meta.get("instrumentType") or "").upper() == "CRYPTOCURRENCY":
            continue
        ex = (meta.get("exchangeName") or "").upper()
        if ex in _BIST_EXCHANGES:
            markets.add(BIST)
        elif ex in _NASDAQ_EXCHANGES:
            markets.add(NASDAQ)
    if not markets:
        return None
    return Detection(markets=frozenset(markets), crypto=False, provider_error=False, found=True)


def _detect_market(raw: str) -> Detection:
    """Yahoo araması ile piyasa tespiti (cache'li)."""
    key = f"_market_detect_{raw.upper()}"
    if cache_utils.has(key):
        return cache_utils.get(key)
    det = _query_detection(raw)
    if not det.found and not det.provider_error:
        fallback = _chart_detection(raw)
        if fallback is not None:
            logger.info("market_detect_chart_fallback symbol=%s markets=%s", raw, sorted(fallback.markets))
            det = fallback
    if not det.provider_error:
        cache_utils.set(key, det, ttl=_TTL_FOUND if det.found else _TTL_NOT_FOUND)
    return det


def _canonicalize(symbol: str, market: str) -> str:
    if market == BIST:
        return symbol if symbol.endswith(BIST_SUFFIX) else symbol + BIST_SUFFIX
    # NASDAQ: .IS asla taşımaz
    if symbol.endswith(BIST_SUFFIX):
        symbol = symbol[: -len(BIST_SUFFIX)]
    return symbol


def _provider_error_msg(original: str, market: Optional[str] = None) -> str:
    where = f"{market} piyasasında" if market else "piyasa bilgisi"
    return (
        f"'{original}' için {where} şu an doğrulanamıyor (sağlayıcı geçici olarak "
        "erişilemez). Lütfen biraz sonra tekrar deneyin. BIST sembolleri için "
        ".IS uzantısı veya BIST: öneki kullanın."
    )


def resolve(raw: str, *, detect: Optional[Callable[[str], Detection]] = None) -> MarketSymbol:
    """Ham sembolü NASDAQ/BIST MarketSymbol'e çevirir.

    Piyasa belirlenemezse varsayım yapılmaz; `UnsupportedSymbolError` fırlatır.
    """
    original = (raw or "").strip().upper()
    if not original:
        raise UnsupportedSymbolError("Sembol boş olamaz.")

    # Açık piyasa öneki: NASDAQ:NVDA, BIST:THYAO
    explicit: Optional[str] = None
    symbol = original
    if ":" in original:
        prefix, rest = original.split(":", 1)
        if prefix == NASDAQ:
            explicit, symbol = NASDAQ, rest.strip()
        elif prefix == BIST:
            explicit, symbol = BIST, rest.strip()

    if not symbol:
        raise UnsupportedSymbolError(f"'{original}' geçersiz sembol.")

    # Kripto: çift formatı her zaman reddedilir; tek kelime eşleşmesi yalnızca
    # açık piyasa öneki YOKKEN uygulanır (H3).
    if _looks_like_crypto_pair(symbol):
        raise UnsupportedSymbolError(f"'{original}' {_CRYPTO_MSG}")

    if not _SYMBOL_RE.match(symbol):
        raise UnsupportedSymbolError(
            f"'{original}' geçersiz sembol biçimi. "
            "Örnek: NVDA (NASDAQ), THYAO.IS (BIST)."
        )

    detector = detect or _detect_market
    probe = symbol[: -len(BIST_SUFFIX)] if symbol.endswith(BIST_SUFFIX) else symbol
    det = detector(probe)

    if det.crypto and not det.markets:
        raise UnsupportedSymbolError(f"'{original}' {_CRYPTO_MSG}")
    if det.provider_error and not det.found and symbol in _CRYPTO_BASES:
        raise UnsupportedSymbolError(f"'{original}' {_CRYPTO_MSG}")

    if explicit is not None:
        if det.provider_error and not det.found:
            raise UnsupportedSymbolError(_provider_error_msg(original, explicit))
        if det.markets and explicit not in det.markets:
            other = sorted(det.markets)[0]
            raise UnsupportedSymbolError(
                f"'{original}' {other} piyasasına ait görünüyor; "
                f"{explicit} olarak kullanılamaz."
            )
        if not det.found:
            raise UnsupportedSymbolError(
                f"'{original}' {explicit} piyasasında bulunamadı."
            )
        market = explicit
    elif symbol.endswith(BIST_SUFFIX):
        # .IS açık piyasa bilgisidir; yalnızca başka piyasaya ait olduğu
        # kanıtlanırsa reddedilir.
        if det.markets and NASDAQ in det.markets and BIST not in det.markets:
            raise UnsupportedSymbolError(
                f"'{original}' NASDAQ sembolü; BIST için .IS uzantısı kullanılamaz. "
                f"NASDAQ olarak '{probe}' deneyin."
            )
        market = BIST
    else:
        if len(det.markets) > 1:
            raise UnsupportedSymbolError(
                f"'{original}' hem NASDAQ hem BIST'te mevcut görünüyor. "
                f"Piyasa öneki kullanın: NASDAQ:{symbol} veya BIST:{symbol}."
            )
        if len(det.markets) == 1:
            market = next(iter(det.markets))
        elif det.provider_error:
            raise UnsupportedSymbolError(_provider_error_msg(original))
        else:
            raise UnsupportedSymbolError(
                f"'{original}' tanınan bir NASDAQ/BIST sembolü değil. "
                "NASDAQ için sade kod (NVDA), BIST için .IS (THYAO.IS) veya "
                "piyasa öneki (NASDAQ:NVDA) kullanın."
            )

    canonical = _canonicalize(symbol, market)
    return MarketSymbol(input=original, market=market, symbol=canonical)


def canonical(raw: str, *, detect: Optional[Callable[[str], Detection]] = None) -> str:
    return resolve(raw, detect=detect).symbol


def market_of(raw: str, *, detect: Optional[Callable[[str], Detection]] = None) -> str:
    return resolve(raw, detect=detect).market
