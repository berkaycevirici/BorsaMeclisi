import asyncio
import logging
import re
import time
import uuid
import requests as _requests
from .telegram_utils import send_to_telegram, TELEGRAM_TOKEN
from . import markets
from .redact import redact
from . import telegram_links

logger = logging.getLogger(__name__)


# ── helpers ───────────────────────────────────────────────────────────────────

_LINK_RE = re.compile(r"^/(?:start|bagla|bağla)\s+([A-Za-z0-9]{6,12})$", re.IGNORECASE)


def parse_ticker(text: str) -> str | None:
    text = text.upper().strip()
    for w in ["ANALİZ ET", "ANALIZ ET", "AL MI", "SAT MI", "HAKKINDA", "NE DÜŞÜNÜYORSUN", "?"]:
        text = text.replace(w, "")
    m = re.search(r'\b([A-Z0-9]{1,6}(?:\.[A-Z]{1,3})?)\b', text)
    return m.group(1) if m else None


def format_synthesis(ticker: str, s: dict) -> str:
    labels = {"BUY": "✅ ALIŞ", "SELL": "🔴 SATIŞ", "HOLD": "🟡 BEKLEME", "WAIT": "⏳ KATALİZÖR BEKLE"}
    verdict = labels.get(s.get("verdict", "WAIT"), s.get("verdict", ""))
    score = s.get("confidence_score", 0)
    summary = s.get("summary_one_line", "")

    msg = f"📊 *BorsaMeclisi — {ticker}*\n"
    market = s.get("market") or (s.get("data_quality") or {}).get("market")
    if market:
        msg += f"*Piyasa:* {market}\n"
    msg += f"\n*Karar:* {verdict}\n*Güven skoru:* {score:.1f}/100 (kalibre olasılık değildir)\n\n"
    msg += f"_{summary}_\n\n"

    for p in s.get("convergence_points", [])[:3]:
        msg += f"✅ {p}\n"

    risks = s.get("key_risk_factors", [])[:2]
    if risks:
        msg += "\n"
        for r in risks:
            pt = r.get("point", r) if isinstance(r, dict) else r
            msg += f"⚠️ {pt}\n"

    watch = s.get("what_to_watch", [])[:2]
    if watch:
        msg += "\n"
        for w in watch:
            msg += f"🎯 {w}\n"

    msg += "\n_Bu eğitim amaçlıdır, yatırım tavsiyesi değildir._"
    return msg[:4000]


REPORT_MAX_LEN = 3500


def _chunks(lines: list[str], limit: int = REPORT_MAX_LEN) -> list[str]:
    chunks, current = [], ""
    for line in lines:
        # Tek başına sınırdan uzun satırı da parçala (Telegram 4096 limiti)
        parts = [line[i:i + limit] for i in range(0, len(line), limit)] or [""]
        for part in parts:
            candidate = f"{current}\n{part}" if current else part
            if len(candidate) > limit and current:
                chunks.append(current)
                current = part
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks or [""]


def format_report_messages(ticker: str, market: str | None, created_at: str,
                           s: dict) -> list[str]:
    """Depodaki nihai sentezden Telegram rapor mesaj(lar)ı üretir.

    Sadece mevcut alanlar kullanılır; olmayan bilgi üretilmez.
    """
    labels = {"BUY": "ALIŞ", "SELL": "SATIŞ", "HOLD": "BEKLEME", "WAIT": "KATALİZÖR BEKLE"}
    verdict = labels.get(s.get("verdict", ""), s.get("verdict", "—"))
    score = s.get("confidence_score")
    lines = [
        "📊 BorsaMeclisi — Analiz Raporu",
        f"Hisse: {ticker}",
    ]
    if market:
        lines.append(f"Piyasa: {market}")
    if created_at:
        lines.append(f"Analiz zamanı: {created_at}")
    lines += [
        f"Değerlendirme: {verdict}",
        f"Güven skoru: {score}/100 (kalibre olasılık değildir)" if score is not None
        else "Güven skoru: —",
    ]
    if s.get("summary_one_line"):
        lines += ["", "Özet:", s["summary_one_line"]]

    agents = s.get("first_round_arguments") or []
    if agents:
        lines += ["", "Ajan Görüşleri:"]
        for a in agents[:4]:
            thesis = (a.get("main_thesis") or "").strip()
            if thesis:
                lines.append(
                    f"- {str(a.get('agent', '')).upper()} ({a.get('stance', '—')}): "
                    f"{thesis[:280]}"
                )

    risks = s.get("key_risk_factors") or []
    if risks:
        lines += ["", "Temel Riskler:"]
        for r in risks[:5]:
            point = r.get("point", r) if isinstance(r, dict) else r
            lines.append(f"- {str(point)[:220]}")

    unresolved = s.get("unresolved_contradictions") or []
    if unresolved:
        lines += ["", f"Çözülmemiş çelişkiler: {len(unresolved)}"]
        for c in unresolved[:3]:
            topic = c.get("topic") if isinstance(c, dict) else str(c)
            if topic:
                lines.append(f"- {topic[:200]}")

    dq = s.get("data_quality") or {}
    if dq:
        sources = ", ".join(dq.get("sources") or [])
        if sources:
            lines += ["", f"Veri kaynakları: {sources[:300]}"]
        missing = dq.get("missing_fields") or []
        if missing:
            lines.append(f"Eksik veri: {', '.join(missing)[:300]}")
        if dq.get("fallback_used"):
            lines.append("Not: Bazı veriler fallback (güncel olmayabilir) kaynaklıdır.")

    lines += [
        "",
        s.get("disclaimer") or "Bu eğitim amaçlıdır, yatırım tavsiyesi değildir.",
    ]
    return _chunks(lines)


WELCOME = (
    "👋 *BorsaMeclisi Bot'a Hoş Geldiniz!*\n\n"
    "Bir hisse kodu gönderin, 4 yapay zeka ajanı sizin için tartışsın\\.\n\n"
    "📌 *Örnekler:*\n`NVDA` · `AAPL` · `THYAO\\.IS` · `EREGL\\.IS`\n\n"
    "_Analiz 2–3 dakika sürebilir\\._"
)


# ── debate runner ─────────────────────────────────────────────────────────────

async def run_debate_and_respond(ticker: str, chat_id: str):
    from .graph import build_debate_graph

    graph = build_debate_graph(None)
    state = {
        "ticker": ticker, "user_question": "Bu hisseyi alalım mı?",
        "current_round": 0, "max_rounds": 2,
        "arguments": [], "contradictions": [], "user_interrupts": [],
        "synthesis": None, "market_data_cache": {}, "news_cache": {}, "macro_cache": {},
        "market_snapshot": {},
        "debate_status": "pending", "session_id": str(uuid.uuid4()),
        "start_timestamp": time.time(), "round_timings": {}, "error": "",
    }
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    synthesis = None

    try:
        async for event in graph.astream_events(state, config, version="v2"):
            if event["event"] == "on_chain_end" and event.get("name") == "synthesize":
                out = event.get("data", {}).get("output", {})
                if out:
                    synthesis = out.get("synthesis")
    except Exception as e:
        logger.error(f"Bot debate error [{ticker}]: {e}")
        await asyncio.to_thread(send_to_telegram, chat_id, f"❌ *{ticker}* analizi sırasında hata oluştu\\.")
        return

    if synthesis:
        msg = format_synthesis(ticker, synthesis)
        await asyncio.to_thread(send_to_telegram, chat_id, msg)
    else:
        await asyncio.to_thread(send_to_telegram, chat_id, f"❌ *{ticker}* için sentez oluşturulamadı\\.")


# ── message handler ───────────────────────────────────────────────────────────

async def handle_telegram_update(update: dict):
    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = str(message.get("chat", {}).get("id", ""))
    text = (message.get("text") or "").strip()
    if not text or not chat_id:
        return

    link_match = _LINK_RE.match(text.strip())
    if link_match:
        user_id = await asyncio.to_thread(telegram_links.consume_code, link_match.group(1))
        if user_id and telegram_links.set_link(user_id, chat_id):
            await asyncio.to_thread(
                send_to_telegram, chat_id,
                "✅ Telegram hesabınız BorsaMeclisi oturumunuza bağlandı.\n"
                "Artık web raporlarındaki \"Telegram'dan Rapor Al\" butonunu kullanabilirsiniz.",
            )
        else:
            await asyncio.to_thread(
                send_to_telegram, chat_id,
                "❌ Bağlantı kodu geçersiz veya süresi dolmuş. Siteden yeni kod alın.")
        return

    if text.lower().startswith("/start"):
        await asyncio.to_thread(send_to_telegram, chat_id, WELCOME)
        return

    ticker = parse_ticker(text)
    if not ticker:
        await asyncio.to_thread(send_to_telegram, chat_id,
            "❓ Hisse kodu anlaşılamadı\\.\nÖrnek: `NVDA` \\(NASDAQ\\), `THYAO\\.IS` \\(BIST\\)")
        return

    try:
        ms = await asyncio.to_thread(markets.resolve, ticker)
    except markets.UnsupportedSymbolError as e:
        await asyncio.to_thread(send_to_telegram, chat_id, f"⚠️ {e}")
        return
    ticker = ms.symbol

    wait = _rate_limit_wait(chat_id)
    if wait:
        await asyncio.to_thread(
            send_to_telegram, chat_id,
            f"⏳ Çok sık istek\\. Yeni analiz için {wait} sn bekleyin\\.")
        return
    if len(_running_chats) >= _MAX_CONCURRENT_BOT_DEBATES:
        await asyncio.to_thread(
            send_to_telegram, chat_id,
            "⏳ Şu an başka analizler sürüyor\\. Biraz sonra tekrar deneyin\\.")
        return

    _last_request[chat_id] = time.monotonic()
    _running_chats.add(chat_id)
    await asyncio.to_thread(send_to_telegram, chat_id,
        f"🔍 *{ticker}* analizi başlatıldı…\n_Ajanlar tartışıyor, 2–3 dk sürer\\._")
    task = asyncio.create_task(run_debate_and_respond(ticker, chat_id))
    task.add_done_callback(lambda _t: _running_chats.discard(chat_id))


# Kota koruması: aynı sohbetten 2 dk'da bir analiz, aynı anda en fazla 2 analiz.
_BOT_COOLDOWN_SEC = 120
_MAX_CONCURRENT_BOT_DEBATES = 2
_last_request: dict[str, float] = {}
_running_chats: set[str] = set()


def _rate_limit_wait(chat_id: str) -> int:
    last = _last_request.get(chat_id)
    if last is None:
        return 0
    remaining = _BOT_COOLDOWN_SEC - (time.monotonic() - last)
    return int(remaining) + 1 if remaining > 0 else 0


# ── polling loop — non-blocking ───────────────────────────────────────────────

def _get_updates(token: str, offset, timeout: int = 25):
    """Blocking HTTP call — run via asyncio.to_thread."""
    params: dict = {"timeout": timeout, "allowed_updates": ["message"]}
    if offset is not None:
        params["offset"] = offset
    r = _requests.get(
        f"https://api.telegram.org/bot{token}/getUpdates",
        params=params, timeout=timeout + 5,
    )
    return r.json()


def _delete_webhook(token: str):
    try:
        _requests.post(
            f"https://api.telegram.org/bot{token}/deleteWebhook",
            json={"drop_pending_updates": False}, timeout=5,
        )
    except Exception:
        pass


_OFFSET_META_KEY = "tg_update_offset"


def _load_offset() -> int | None:
    try:
        row = telegram_links.TelegramMeta.get_or_none(
            telegram_links.TelegramMeta.key == _OFFSET_META_KEY
        )
        return int(row.value) if row else None
    except Exception:
        return None


def _save_offset(offset: int) -> None:
    try:
        telegram_links.TelegramMeta.replace(
            key=_OFFSET_META_KEY, value=str(offset)
        ).execute()
    except Exception as e:
        logger.warning("Telegram offset kaydedilemedi: %s", redact(e))


def _prime_offset(token: str) -> int | None:
    """İlk çalıştırmada eski bekleyen mesajları atlar; offset'i son mesajdan başlatır."""
    try:
        r = _requests.get(
            f"https://api.telegram.org/bot{token}/getUpdates",
            params={"offset": -1, "timeout": 0, "limit": 1}, timeout=10,
        )
        data = r.json()
        if data.get("ok") and data.get("result"):
            return data["result"][-1]["update_id"] + 1
    except Exception:
        pass
    return None


async def start_polling():
    if not TELEGRAM_TOKEN or TELEGRAM_TOKEN.startswith("your_"):
        logger.warning("TELEGRAM_BOT_TOKEN ayarlı değil — bot başlatılmadı.")
        return

    await asyncio.to_thread(_delete_webhook, TELEGRAM_TOKEN)
    offset = await asyncio.to_thread(_load_offset)
    if offset is None:
        offset = await asyncio.to_thread(_prime_offset, TELEGRAM_TOKEN)
        if offset is not None:
            await asyncio.to_thread(_save_offset, offset)
    logger.info("Telegram bot polling başlatıldı (offset=%s).", offset)

    backoff = 2
    while True:
        try:
            data = await asyncio.to_thread(_get_updates, TELEGRAM_TOKEN, offset)
            if data.get("ok"):
                backoff = 2
                result = data.get("result", [])
                for upd in result:
                    offset = upd["update_id"] + 1
                    asyncio.create_task(handle_telegram_update(upd))
                if result:
                    await asyncio.to_thread(_save_offset, offset)
            else:
                desc = str(data.get("description") or "bilinmeyen hata")
                retry_after = (data.get("parameters") or {}).get("retry_after")
                logger.error("Telegram getUpdates ok=false: %s", redact(desc))
                await asyncio.sleep(min(retry_after or backoff, 60))
                backoff = min(backoff * 2, 60)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error("Telegram polling error: %s", redact(e))
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)
