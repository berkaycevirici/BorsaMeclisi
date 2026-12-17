from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Any
import json
import os
import uuid
import time
import asyncio
import threading
from dotenv import load_dotenv
import logging

load_dotenv()

from .logging_setup import configure_logging
configure_logging()

from .graph import build_debate_graph
from . import llm_manager, markets
from .session import current_user_id, COOKIE_NAME, is_valid_user_id
from .redact import redact
from . import telegram_links, report_store, debate_sessions, debate_runner
import datetime as _dt
from .portfolio import PortfolioItem
from .telegram_utils import send_to_telegram
from .tools import check_manipulation
from .telegram_bot import handle_telegram_update, start_polling, format_report_messages

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(_app):
    polling = asyncio.create_task(start_polling())
    yield
    polling.cancel()


app = FastAPI(lifespan=lifespan)

def allowed_origins() -> list[str]:
    default = (
        "http://localhost:5173,http://localhost:5174,"
        "http://127.0.0.1:5173,http://127.0.0.1:5174"
    )
    raw = os.getenv("CORS_ORIGINS", default)
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return origins or [o.strip() for o in default.split(",")]


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def resolve_market_symbol(ticker: str) -> "markets.MarketSymbol":
    """Sembolü NASDAQ/BIST olarak çözer; desteklenmiyorsa 400 fırlatır."""
    try:
        return await asyncio.to_thread(markets.resolve, ticker)
    except markets.UnsupportedSymbolError as e:
        raise HTTPException(400, str(e))

# ===== PORTFOLIO =====

@app.get("/api/portfolio")
async def get_portfolio(user_id: str = Depends(current_user_id)):
    items = (PortfolioItem.select()
             .where(PortfolioItem.user_id == user_id)
             .order_by(PortfolioItem.added_at.desc()))
    return [{
        "ticker": i.ticker,
        "quantity": i.quantity,
        "avg_price": i.avg_price,
        "currency": i.currency,
        "added_at": i.added_at.isoformat(),
    } for i in items]

@app.post("/api/portfolio")
async def add_to_portfolio(body: dict, user_id: str = Depends(current_user_id)):
    raw_ticker = body.get("ticker", "").strip()
    quantity = float(body.get("quantity", 0) or 0)
    avg_price = float(body.get("avg_price", 0) or 0)
    if not raw_ticker:
        raise HTTPException(400, "ticker gerekli")
    ms = await resolve_market_symbol(raw_ticker)
    ticker = ms.symbol
    default_currency = "TRY" if ms.market == markets.BIST else "USD"
    currency = (body.get("currency") or default_currency).upper()
    item, created = PortfolioItem.get_or_create(
        user_id=user_id, ticker=ticker,
        defaults={"quantity": quantity, "avg_price": avg_price, "currency": currency},
    )
    if not created:
        item.quantity  = quantity  or item.quantity
        item.avg_price = avg_price or item.avg_price
        item.currency  = currency
        item.save()
    return {"ok": True, "ticker": ticker}

@app.delete("/api/portfolio/{ticker}")
async def remove_from_portfolio(ticker: str, user_id: str = Depends(current_user_id)):
    PortfolioItem.delete().where(
        (PortfolioItem.user_id == user_id) &
        (PortfolioItem.ticker == ticker.upper())
    ).execute()
    return {"ok": True}

# ===== REAL-TIME QUOTE =====

@app.get("/api/quote/{ticker}")
async def get_quote(ticker: str):
    from .tools import quote_for_market
    ms = await resolve_market_symbol(ticker)
    data = await asyncio.to_thread(quote_for_market, ms.symbol, ms.market)
    return data

# ===== PRICE HISTORY (for chart) =====

@app.get("/api/price-history/{ticker}")
async def price_history(ticker: str, days: int = 90):
    from .tools import fh_history
    ms = await resolve_market_symbol(ticker)
    period = "3mo" if days <= 90 else "6mo" if days <= 180 else "1y"
    df = await asyncio.to_thread(fh_history, ms.symbol, period)
    if df.empty:
        return []
    df = df.tail(days)
    return [
        {"date": str(idx.date()), "price": round(float(row["Close"]), 2)}
        for idx, row in df.iterrows()
    ]

# ===== QUICK ANALYSIS =====

@app.get("/api/quick/{ticker}")
async def quick_analysis(ticker: str):
    from .tools import fh_info, quote_for_market
    ms = await resolve_market_symbol(ticker)
    ticker = ms.symbol
    info  = await asyncio.to_thread(fh_info, ticker, ms.market)
    quote = await asyncio.to_thread(quote_for_market, ticker, ms.market)
    manip = await asyncio.to_thread(check_manipulation, ticker)

    score   = 0
    signals = []

    pe = info.get("trailingPE")
    if pe and pe < 15:  score += 20; signals.append(f"Düşük F/K: {pe:.1f}")
    elif pe and pe > 40: score -= 20; signals.append(f"Yüksek F/K: {pe:.1f}")

    roe = info.get("returnOnEquity") or 0
    if roe > 0.2: score += 15; signals.append(f"Yüksek ROE: %{roe*100:.0f}")

    rg = info.get("revenueGrowth") or 0
    if rg > 0.15: score += 15; signals.append(f"Güçlü büyüme: %{rg*100:.0f}")
    elif rg < -0.05: score -= 10; signals.append(f"Gelir düşüşü: %{rg*100:.0f}")

    rec = info.get("recommendationKey", "none")
    if rec == "buy":   score += 20; signals.append("Analistler: AL")
    elif rec == "sell": score -= 20; signals.append("Analistler: SAT")

    if manip.get("risk_score", 0) >= 60:
        score -= 30; signals.append("⚠️ Manipülasyon riski yüksek")

    de = info.get("debtToEquity") or 0
    if de > 200: score -= 15; signals.append(f"Yüksek borç/özsermaye: {de:.0f}%")

    if score >= 30:   verdict = "AL"
    elif score <= -20: verdict = "SAT"
    else:              verdict = "BEKLE"

    return {
        "ticker": ticker,
        "market": ms.market,
        "verdict": verdict,
        "score": score,
        "signals": signals,
        "current_price": quote.get("c"),
        "last_close": quote.get("last_close"),
        "is_fallback": quote.get("is_fallback", False),
        "price_source": quote.get("source"),
        "price_as_of": quote.get("as_of"),
        "manipulation_risk": manip.get("risk_level", "BİLİNMİYOR"),
        "recommendation_key": rec,
    }

# ===== MANIPULATION =====

@app.get("/api/manipulation/{ticker}")
async def manipulation_check(ticker: str):
    ms = await resolve_market_symbol(ticker)
    result = await asyncio.to_thread(check_manipulation, ms.symbol)
    return result

# ===== SESSION =====

@app.get("/api/session")
async def session_info(user_id: str = Depends(current_user_id)):
    """Oturum çerezini garanti eder; kimlik bilgisi döndürmez."""
    return {"ok": True, "anonymous": True}


# ===== TELEGRAM =====

_report_inflight: set[tuple[str, str]] = set()
_report_inflight_lock = threading.Lock()


@app.get("/api/telegram/link")
async def telegram_link_status(user_id: str = Depends(current_user_id)):
    chat = telegram_links.get_link(user_id)
    if not chat:
        chat = await asyncio.to_thread(telegram_links.bootstrap_env_chat, user_id)
    return {"linked": bool(chat)}


@app.post("/api/telegram/link/code")
async def telegram_link_code(user_id: str = Depends(current_user_id)):
    code = await asyncio.to_thread(telegram_links.create_code, user_id)
    return {
        "ok": True,
        "code": code,
        "expires_in": 1800,
        "instructions": f"Telegram botuna /start {code} mesajını gönderin.",
    }


@app.delete("/api/telegram/link")
async def telegram_unlink(user_id: str = Depends(current_user_id)):
    await asyncio.to_thread(telegram_links.remove_link, user_id)
    return {"ok": True, "linked": False}


@app.post("/api/telegram/send")
async def telegram_send(body: dict, user_id: str = Depends(current_user_id)):
    """Serbest metin gönderimi — yalnızca oturuma bağlı chat'e."""
    chat_id = telegram_links.get_link(user_id)
    if not chat_id:
        raise HTTPException(409, "Telegram hesabı bağlı değil. Önce bağlantı kurun.")
    text = body.get("text", "").strip()
    if not text:
        raise HTTPException(400, "text gerekli")
    return await asyncio.to_thread(send_to_telegram, chat_id, text)


@app.post("/api/telegram/report")
async def telegram_report(body: dict, user_id: str = Depends(current_user_id)):
    """Kullanıcının kendi analiz raporunu bağlı Telegram hesabına gönderir."""
    session_id = (body.get("session_id") or "").strip()
    if not session_id:
        raise HTTPException(400, "session_id gerekli")

    chat_id = telegram_links.get_link(user_id)
    if not chat_id:
        chat_id = await asyncio.to_thread(telegram_links.bootstrap_env_chat, user_id)
    if not chat_id:
        raise HTTPException(409, "Telegram hesabı bağlı değil. Önce bağlantı kurun.")

    record = report_store.get(user_id, session_id)
    if not record:
        raise HTTPException(404, "Bu oturum için kayıtlı rapor bulunamadı.")

    key = (user_id, session_id)
    with _report_inflight_lock:
        if key in _report_inflight:
            raise HTTPException(409, "Bu rapor için gönderim zaten devam ediyor.")
        _report_inflight.add(key)

    try:
        messages = format_report_messages(
            record.get("ticker", ""),
            record.get("market"),
            record.get("created_at", ""),
            record.get("synthesis", {}),
        )
        results = []
        for message in messages:
            results.append(
                await asyncio.to_thread(send_to_telegram, chat_id, message, None)
            )
    finally:
        with _report_inflight_lock:
            _report_inflight.discard(key)

    ok = all(r.get("ok") for r in results)
    error = next((r.get("error") for r in results if not r.get("ok")), None)
    payload = {
        "ok": ok,
        "parts": len(results),
        "message_ids": [r.get("message_id") for r in results if r.get("ok")],
    }
    if error:
        payload["error"] = error
    return payload

@app.post("/webhook/telegram")
async def telegram_webhook(update: dict, request: Request):
    """Webhook modu (production/ngrok). Yerelde varsayılan polling'dir.

    TELEGRAM_WEBHOOK_SECRET tanımlı değilse webhook kapalıdır; tanımlıysa Telegram'ın
    X-Telegram-Bot-Api-Secret-Token başlığı bu değerle eşleşmelidir.
    """
    secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise HTTPException(404, "Webhook devre dışı")
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
        raise HTTPException(403, "Geçersiz webhook imzası")
    asyncio.create_task(handle_telegram_update(update))
    return {"ok": True}

# ===== HEALTH =====

def _env_configured(name: str) -> bool:
    value = os.getenv(name, "").strip()
    return bool(value) and not value.startswith("your_")


@app.get("/api/health")
async def health_check():
    """Hangi sağlayıcıların yapılandırıldığını gösterir (anahtar değerleri döndürmez)."""
    return {
        "status": "online",
        "models_available": llm_manager.available_models(),
        "apis_available": {
            "gemini": _env_configured("GOOGLE_API_KEY") or _env_configured("GOOGLE_API_KEYS"),
            "finnhub": _env_configured("FINNHUB_API_KEY"),
            "fred": _env_configured("FRED_API_KEY"),
            "newsapi": _env_configured("NEWS_API_KEY"),
            "telegram": _env_configured("TELEGRAM_BOT_TOKEN"),
            "sec_edgar": True,
            "yfinance": True,
        },
    }


import re

@app.websocket("/ws/debate")
async def debate_endpoint(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin and origin not in allowed_origins():
        await websocket.close(code=1008)
        return

    user_id = websocket.cookies.get(COOKIE_NAME)
    if not is_valid_user_id(user_id):
        # Oturum çerezi yoksa analiz başlatılmaz (rapor sahipliği için gerekli)
        await websocket.close(code=1008)
        return

    await websocket.accept()
    session = None
    queue = None
    reader = None
    try:
        init_msg = await websocket.receive_json()
        session_id = str(init_msg.get("session_id") or uuid.uuid4())
        ticker = (init_msg.get("ticker") or "NVDA").upper().strip()
        question = str(init_msg.get("question") or "").strip()[:300] or "Bu hisseyi alalım mı?"

        session, created = await debate_sessions.get_or_create(
            session_id, user_id, ticker
        )
        if session.user_id != user_id:
            await websocket.close(code=1008)
            return

        if created:
            debate_runner.start(session, question)

        snapshot, queue = await session.attach()
        reader = asyncio.create_task(_read_interrupts(websocket, session))
        replayed = len(snapshot)
        for event in snapshot:
            await websocket.send_json(event)

        if any(e.get("type") == "complete" for e in snapshot):
            await websocket.close()
            return

        while True:
            idx, event = await queue.get()
            if idx < replayed:
                continue
            await websocket.send_json(event)
            if event.get("type") == "complete":
                await websocket.close()
                return

    except WebSocketDisconnect:
        print(f"Client {session.session_id if session else '?'} disconnected (analiz sürüyor)")
    except Exception as e:
        print(f"WebSocket error: {redact(e)}")
        try:
            await websocket.send_json({"type": "error", "message": redact(str(e))})
            await websocket.close()
        except Exception:
            pass
    finally:
        if reader is not None:
            reader.cancel()
        if session is not None and queue is not None:
            session.detach(queue)


_INTERRUPT_TARGETS = {"bull", "bear", "technical", "macro", "all"}


async def _read_interrupts(websocket: WebSocket, session) -> None:
    """Analiz sürerken istemciden gelen itirazları okur; moderatör ve sentez kullanır."""
    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict) or msg.get("type") != "interrupt":
                continue
            payload = msg.get("payload") or {}
            target = str(payload.get("target") or "").lower()
            text = str(payload.get("message") or "").strip()
            if target not in _INTERRUPT_TARGETS or not text:
                continue
            if session.status != "running":
                continue
            item = session.add_interrupt(target, text)
            await session.emit({
                "type": "interrupt_ack",
                "accepted": item is not None,
                "target": target,
                "message": item["message"] if item else text[:500],
            })
    except (WebSocketDisconnect, asyncio.CancelledError):
        return
    except Exception as e:
        print(f"Interrupt reader error: {redact(e)}")
