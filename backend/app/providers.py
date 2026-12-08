"""Harici finansal veri sağlayıcı adaptörleri.

Her adaptör normalize bir sözlük döndürür:

    {
      "available": bool,
      "source": str,
      "fetched_at": ISO8601,
      "as_of": ISO8601 | None,
      "items": list,
      "errors": list,
      "is_fallback": bool,
      ...
    }

Erişimi olmayan sağlayıcılar `available=False` + `reason` ile döner;
sahte veri üretilmez.
"""

import os
import re
import datetime
import logging

import requests

from . import cache_utils
from .redact import redact

logger = logging.getLogger(__name__)

_HTTP_TIMEOUT = 8

_SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
_SEC_ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{doc}"
_SEC_FORMS = {"10-K", "10-Q", "8-K", "20-F", "6-K", "DEF 14A"}


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _unavailable(source: str, reason: str, **extra) -> dict:
    payload = {
        "available": False,
        "source": source,
        "reason": reason,
        "fetched_at": _now_iso(),
        "as_of": None,
        "items": [],
        "errors": [reason],
        "is_fallback": False,
    }
    payload.update(extra)
    return payload


def _sec_headers() -> dict:
    # SEC, açıklayıcı User-Agent zorunlu tutar.
    ua = os.getenv(
        "SEC_EDGAR_USER_AGENT",
        "BorsaMeclisi/1.0 (contact: admin@borsameclisi.local)",
    )
    return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}


# ---------------------------------------------------------------------------
# SEC EDGAR — ABD'de SEC'e raporlayan şirketler (NASDAQ bunun alt kümesi)
# ---------------------------------------------------------------------------


def sec_cik_map() -> dict:
    key = "_sec_cik_map"
    if cache_utils.has(key):
        return cache_utils.get(key)
    try:
        r = requests.get(_SEC_TICKERS_URL, headers=_sec_headers(), timeout=_HTTP_TIMEOUT)
        r.raise_for_status()
        mapping = {}
        for row in r.json().values():
            ticker = (row.get("ticker") or "").upper()
            if ticker:
                mapping[ticker] = {
                    "cik": int(row["cik_str"]),
                    "title": row.get("title", ""),
                }
        cache_utils.set(key, mapping, ttl=7 * 86400)
        return mapping
    except Exception as e:
        logger.warning("sec_cik_map_failed err=%s", e)
        return {}


def get_sec_filings(symbol: str, limit: int = 5) -> dict:
    tick = symbol.upper().strip()
    info = sec_cik_map().get(tick)
    if not info:
        return _unavailable("SEC EDGAR", f"SEC kaydı bulunamadı: {tick}")
    cik = f"{info['cik']:010d}"
    try:
        r = requests.get(
            _SEC_SUBMISSIONS.format(cik=cik),
            headers=_sec_headers(),
            timeout=_HTTP_TIMEOUT,
        )
        r.raise_for_status()
        recent = r.json().get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        reports = recent.get("reportDate", [])
        accessions = recent.get("accessionNumber", [])
        docs = recent.get("primaryDocument", [])

        items = []
        for i, form in enumerate(forms):
            if form not in _SEC_FORMS:
                continue
            accession = accessions[i] if i < len(accessions) else ""
            doc = docs[i] if i < len(docs) else ""
            url = None
            if accession and doc:
                url = _SEC_ARCHIVE.format(
                    cik=int(info["cik"]),
                    accession=accession.replace("-", ""),
                    doc=doc,
                )
            items.append({
                "type": form,
                "company": info.get("title"),
                "filed_at": dates[i] if i < len(dates) else None,
                "period": reports[i] if i < len(reports) and reports[i] else None,
                "document_id": accession or None,
                "url": url,
                "source": "SEC EDGAR",
            })
            if len(items) >= limit:
                break

        return {
            "available": True,
            "source": "SEC EDGAR",
            "cik": info["cik"],
            "company": info.get("title"),
            "fetched_at": _now_iso(),
            "as_of": items[0]["filed_at"] if items else None,
            "items": items,
            "errors": [],
            "is_fallback": False,
        }
    except Exception as e:
        logger.warning("sec_filings_failed symbol=%s err=%s", tick, redact(e))
        return _unavailable("SEC EDGAR", f"SEC EDGAR erişim hatası: {redact(e)}")


# ---------------------------------------------------------------------------
# SEC XBRL — serbest nakit akışı (10-K: işletme nakit akışı − capex)
# ---------------------------------------------------------------------------

_SEC_CONCEPT = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{tag}.json"

_OCF_TAGS = (
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
)
_CAPEX_TAGS = (
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
    "PaymentsForConstructionInProcess",
)


def _sec_annual_value(cik: str, tag: str):
    r = requests.get(
        _SEC_CONCEPT.format(cik=cik, tag=tag),
        headers=_sec_headers(),
        timeout=_HTTP_TIMEOUT,
    )
    r.raise_for_status()
    units = (r.json().get("units") or {}).get("USD") or []
    annual = [
        e for e in units
        if e.get("val") is not None and str(e.get("form", "")).startswith("10-K")
        and (e.get("fp") == "FY" or e.get("fp") in (None, ""))
    ]
    if not annual:
        annual = [e for e in units if e.get("val") is not None]
    if not annual:
        return None
    annual.sort(key=lambda e: (str(e.get("end") or ""), str(e.get("filed") or "")))
    return annual[-1]


def get_sec_free_cash_flow(symbol: str) -> dict:
    """NASDAQ şirketleri için SEC 10-K verisinden FCF.

    FCF = NetCashProvidedByUsedInOperatingActivities − |capex|
    """
    key = f"_sec_fcf_{symbol.upper()}"
    if cache_utils.has(key):
        return cache_utils.get(key)

    tick = symbol.upper().strip()
    info = sec_cik_map().get(tick)
    if not info:
        result = _unavailable("SEC EDGAR XBRL", f"SEC kaydı bulunamadı: {tick}")
        cache_utils.set(key, result, ttl=3600)
        return result

    cik = f"{info['cik']:010d}"
    try:
        ocf = None
        ocf_tag = None
        for tag in _OCF_TAGS:
            try:
                ocf = _sec_annual_value(cik, tag)
                if ocf:
                    ocf_tag = tag
                    break
            except Exception:
                continue
        capex = None
        capex_tag = None
        for tag in _CAPEX_TAGS:
            try:
                capex = _sec_annual_value(cik, tag)
                if capex:
                    capex_tag = tag
                    break
            except Exception:
                continue

        if not ocf:
            result = _unavailable(
                "SEC EDGAR XBRL",
                "İşletme nakit akışı (10-K) bulunamadı.",
            )
            cache_utils.set(key, result, ttl=3600)
            return result

        ocf_val = float(ocf["val"])
        capex_val = abs(float(capex["val"])) if capex else 0.0
        fcf = ocf_val - capex_val
        result = {
            "available": True,
            "source": "SEC EDGAR XBRL",
            "value": fcf,
            "currency": "USD",
            "operating_cash_flow": ocf_val,
            "capex": capex_val,
            "as_of": ocf.get("end"),
            "filed_at": ocf.get("filed"),
            "fy": ocf.get("fy"),
            "fp": ocf.get("fp"),
            "concepts": [ocf_tag] + ([capex_tag] if capex_tag else []),
            "fetched_at": _now_iso(),
            "errors": [],
            "is_fallback": False,
        }
        cache_utils.set(key, result, ttl=24 * 3600)
        return result
    except Exception as e:
        logger.warning("sec_fcf_failed symbol=%s err=%s", tick, redact(e))
        result = _unavailable("SEC EDGAR XBRL", f"SEC XBRL erişim hatası: {redact(e)}")
        cache_utils.set(key, result, ttl=3600)
        return result


# ---------------------------------------------------------------------------
# KAP — Türkiye Kamuyu Aydınlatma Platformu
# ---------------------------------------------------------------------------
# KAP'ın genel erişimli, dokümante edilmiş bir public API'si yoktur.
# Bu adaptör yalnızca KAP_API_URL yapılandırıldığında çalışır; aksi halde
# "erişilemiyor" döner. Sözleşme: GET {KAP_API_URL}?ticker=...&limit=...
# yanıtı: {"items": [{"type","title","published_at","url"}]}


def get_kap_filings(symbol: str, limit: int = 5) -> dict:
    base = os.getenv("KAP_API_URL", "").strip()
    if not base:
        return _unavailable(
            "KAP",
            "KAP için genel erişimli resmi API yok. KAP_API_URL tanımlı değil.",
        )
    tick = symbol.upper().replace(".IS", "").strip()
    try:
        r = requests.get(
            base,
            params={"ticker": tick, "limit": limit},
            timeout=_HTTP_TIMEOUT,
        )
        r.raise_for_status()
        rows = r.json().get("items", [])
        items = [{
            "type": row.get("type"),
            "title": row.get("title"),
            "filed_at": row.get("published_at"),
            "period": row.get("period"),
            "document_id": row.get("id"),
            "url": row.get("url"),
            "source": "KAP",
        } for row in rows[:limit]]
        return {
            "available": True,
            "source": "KAP",
            "fetched_at": _now_iso(),
            "as_of": items[0]["filed_at"] if items else None,
            "items": items,
            "errors": [],
            "is_fallback": False,
        }
    except Exception as e:
        logger.warning("kap_filings_failed symbol=%s err=%s", tick, redact(e))
        return _unavailable("KAP", f"KAP erişim hatası: {redact(e)}")


# ---------------------------------------------------------------------------
# TCMB EVDS — Türkiye makro verileri (API anahtarı gerekir)
# ---------------------------------------------------------------------------

_EVDS_URL = "https://evds2.tcmb.gov.tr/service/evds/"


def get_evds_macro(series: str | None = None, days: int = 365) -> dict:
    api_key = os.getenv("EVDS_API_KEY", "").strip()
    series = (series if series is not None else os.getenv("EVDS_SERIES", "")).strip()
    if not api_key:
        return _unavailable(
            "TCMB EVDS",
            "EVDS_API_KEY tanımlı değil. TCMB EVDS anahtarı gereklidir.",
        )
    if not series:
        return _unavailable(
            "TCMB EVDS",
            "EVDS_SERIES tanımlı değil (virgülle ayrılmış seri kodları).",
        )
    end = datetime.date.today()
    start = end - datetime.timedelta(days=days)
    try:
        r = requests.get(
            _EVDS_URL,
            params={
                "series": series,
                "startDate": start.strftime("%d-%m-%Y"),
                "endDate": end.strftime("%d-%m-%Y"),
                "type": "json",
            },
            headers={"key": api_key},
            timeout=_HTTP_TIMEOUT,
        )
        r.raise_for_status()
        observations = []
        for row in r.json().get("items", []):
            date_val = None
            for k, v in row.items():
                if k.lower() in ("tarih", "date", "unix time", "unixtime"):
                    date_val = v
                    break
            for k, v in row.items():
                if k.lower() in ("tarih", "date", "unix time", "unixtime"):
                    continue
                observations.append({
                    "series": k,
                    "date": date_val,
                    "value": v,
                })
        as_of = observations[-1]["date"] if observations else None
        return {
            "available": True,
            "source": "TCMB EVDS",
            "fetched_at": _now_iso(),
            "as_of": as_of,
            "items": observations,
            "errors": [],
            "is_fallback": False,
        }
    except Exception as e:
        logger.warning("evds_failed err=%s", redact(e))
        return _unavailable("TCMB EVDS", f"TCMB EVDS erişim hatası: {redact(e)}")


# ---------------------------------------------------------------------------
# FRED — ABD makro verileri (ücretsiz API anahtarı)
# ---------------------------------------------------------------------------


def _fred_static_fallback() -> dict:
    values = cache_utils.get_cached_macro_fallback()
    return {
        "available": False,
        "source": "static-fallback",
        "reason": "FRED verisi alınamadı; statik değerler gösteriliyor (güncel değildir).",
        "fetched_at": _now_iso(),
        "as_of": None,
        "values": values,
        "observations": {},
        "items": [],
        "errors": ["fred_unavailable"],
        "is_fallback": True,
    }


def get_fred_macro() -> dict:
    key = os.getenv("FRED_API_KEY", "").strip()
    if not key or key == "your_fred_api_key_here":
        return _fred_static_fallback()
    try:
        from fredapi import Fred

        fred = Fred(api_key=key)
        fed = fred.get_series("FEDFUNDS")
        cpi = fred.get_series("CPIAUCSL")
        ten = fred.get_series("DGS10")
        unemp = fred.get_series("UNRATE")

        def last(series):
            s = series.dropna()
            return float(s.iloc[-1]), str(s.index[-1].date())

        fed_v, fed_d = last(fed)
        ten_v, ten_d = last(ten)
        unemp_v, unemp_d = last(unemp)
        cpi_clean = cpi.dropna()
        cpi_v = float((cpi_clean.iloc[-1] / cpi_clean.iloc[-13] - 1) * 100)
        cpi_d = str(cpi_clean.index[-1].date())

        observations = {
            "fed_funds_rate": fed_d,
            "cpi_yoy": cpi_d,
            "10y_yield": ten_d,
            "unemployment_rate": unemp_d,
        }
        as_of = max(observations.values())
        return {
            "available": True,
            "source": "FRED",
            "fetched_at": _now_iso(),
            "as_of": as_of,
            "values": {
                "fed_funds_rate": fed_v,
                "cpi_yoy": cpi_v,
                "10y_yield": ten_v,
                "unemployment_rate": unemp_v,
            },
            "observations": observations,
            "items": [],
            "errors": [],
            "is_fallback": False,
        }
    except Exception as e:
        logger.warning("fred_failed err=%s", redact(e))
        fallback = _fred_static_fallback()
        fallback["errors"].append(redact(e))
        return fallback


# ---------------------------------------------------------------------------
# Haberler — NewsAPI (TR/EN) + Finnhub fallback, dedupe edilmiş
# ---------------------------------------------------------------------------


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _news_key(item: dict) -> str:
    return (item.get("url") or _norm_text(item.get("title", ""))).lower()


def dedupe_news(items: list) -> list:
    seen = set()
    out = []
    for it in items:
        k = _news_key(it)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(it)
    return out


def get_news(symbol: str, market: str, company: str | None = None, limit: int = 10) -> dict:
    from . import tools  # gecikmeli import (döngüyü önler)

    query = symbol.upper().replace(".IS", "")
    if company:
        query = f'"{company}" OR {query}'
    raw = []
    errors = []

    newsapi = tools.get_newsapi()
    if newsapi:
        languages = ["tr", "en"] if market == "BIST" else ["en"]
        for lang in languages:
            try:
                data = newsapi.get_everything(
                    q=query, language=lang, sort_by="publishedAt", page_size=limit
                )
                for a in data.get("articles", []):
                    raw.append({
                        "title": a.get("title"),
                        "url": a.get("url"),
                        "source": (a.get("source") or {}).get("name"),
                        "published_at": a.get("publishedAt"),
                        "provider": "newsapi",
                    })
            except Exception as e:
                errors.append(f"newsapi:{e}")

    if not raw and market == "NASDAQ":
        try:
            today = datetime.date.today()
            from_date = today - datetime.timedelta(days=30)
            rows = tools.fh_get("/company-news", {
                "symbol": symbol.upper(),
                "from": from_date.isoformat(),
                "to": today.isoformat(),
            })
            if isinstance(rows, list):
                for n in rows:
                    ts = n.get("datetime")
                    published = None
                    if isinstance(ts, (int, float)):
                        published = datetime.datetime.fromtimestamp(
                            ts, datetime.timezone.utc
                        ).isoformat()
                    raw.append({
                        "title": n.get("headline"),
                        "url": n.get("url"),
                        "source": n.get("source"),
                        "published_at": published,
                        "provider": "finnhub",
                    })
        except Exception as e:
            errors.append(f"finnhub_news:{e}")

    items = dedupe_news([i for i in raw if i.get("title")])
    items.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    items = items[:limit]

    return {
        "available": bool(items),
        "source": sorted({i["provider"] for i in items}) if items else "news",
        "fetched_at": _now_iso(),
        "as_of": items[0]["published_at"] if items else None,
        "items": items,
        "errors": errors,
        "is_fallback": False,
    }
