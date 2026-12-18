"""Analiz akışını WebSocket'ten bağımsız çalıştırır ve oturuma olay yazar."""

import asyncio
import logging
import time
import uuid
import datetime

from .graph import build_debate_graph
from . import report_store, llm_manager
from .redact import redact

logger = logging.getLogger(__name__)

AGENTS = ["bull", "bear", "technical", "macro"]

PHASE_MAP = {
    "moderator_dispatch": "data_preparing",
    "bull": "round1", "bear": "round1", "technical": "round1", "macro": "round1",
    "moderator_route": "moderator",
    "round2": "round2",
    "synthesize": "synthesis",
}


def _node_of(event: dict) -> str | None:
    tags = event.get("tags", [])
    node = next((t.replace("agent_", "") for t in tags if t.startswith("agent_")), None)
    return node or event.get("metadata", {}).get("langgraph_node") or event.get("name")


async def run_debate(session, question: str = "Bu hisseyi alalım mı?") -> None:
    graph = build_debate_graph(None)
    state = {
        "ticker": session.ticker,
        "user_question": question,
        "current_round": 0,
        "max_rounds": 3,
        "arguments": [],
        "agent_errors": [],
        "contradictions": [],
        "user_interrupts": [],
        "synthesis": None,
        "market_data_cache": {},
        "news_cache": {},
        "macro_cache": {},
        "market_snapshot": {},
        "debate_status": "pending",
        "session_id": session.session_id,
        "start_timestamp": time.time(),
        "round_timings": {},
        "error": "",
    }
    config = {"configurable": {"thread_id": session.session_id}}

    buffers = {a: "" for a in AGENTS}
    last_emit = {a: 0.0 for a in AGENTS}
    # İstemcide gösterilen metnin uzunluğu ve ajanın ilk kez başladığı bilgisi.
    # Model/anahtar retry'ı veya model fallback'i her denemede yeni bir
    # on_chat_model_start üretir; istemci metni yalnızca ilk denemede temizlenir.
    shown_len = {a: 0 for a in AGENTS}
    started = {a: False for a in AGENTS}
    meta_sent = {a: False for a in AGENTS}   # ---METADATA--- sonrası bildirimi
    last_phase = None

    try:
        async for event in graph.astream_events(state, config, version="v2"):
            kind = event.get("event")
            name = event.get("name")

            if kind == "on_chain_start" and name in PHASE_MAP:
                phase = PHASE_MAP[name]
                if phase != last_phase:
                    last_phase = phase
                    await session.emit({"type": "phase", "phase": phase})

            if kind == "on_chat_model_start":
                node = _node_of(event)
                if node in AGENTS:
                    buffers[node] = ""
                    last_emit[node] = 0.0
                    meta_sent[node] = False
                    if not started[node]:
                        started[node] = True
                        shown_len[node] = 0
                        await session.emit({"type": "agent_start", "agent": node})

            elif kind == "on_chat_model_stream":
                node = _node_of(event)
                if node in AGENTS:
                    if meta_sent[node]:
                        continue
                    chunk = event.get("data", {}).get("chunk", {})
                    # Akış parçası liste olarak da gelebilir (str += list çökmesin)
                    content = llm_manager.content_to_text(getattr(chunk, "content", None))
                    if not content:
                        continue
                    buffers[node] += content
                    display = buffers[node].split("---METADATA---")[0]
                    if "---METADATA---" in buffers[node]:
                        # Görünür metin bitti; model artık ayırıcı sonrası JSON
                        # metadata'sını üretiyor (bu 15-20 sn sürebilir). Son
                        # parçayı throttle'a takılmadan hemen yayınla ve
                        # istemciye "kanıtlar hazırlanıyor" durumunu bildir.
                        meta_sent[node] = True
                        display = display.strip()
                        if display and len(display) >= shown_len[node]:
                            shown_len[node] = len(display)
                            await session.emit({
                                "type": "token_snapshot", "agent": node,
                                "content": display, "timestamp": time.time(),
                            })
                        await session.emit({"type": "agent_finalizing", "agent": node})
                        continue
                    now = time.monotonic()
                    # Retry/fallback denemesi: yeni metin, önceki gösterimi
                    # geçene kadar ekrana yazılmaz; böylece yarım kalan deneme
                    # ekrandaki yazıyı silmez/kısaltmaz. Nihai metin ajan
                    # bitince on_chain_end'de yine tam olarak gönderilir.
                    if len(display) < shown_len[node]:
                        continue
                    # Idempotent anlık görüntü: istemci metni eklemez, set eder.
                    # Bu, parça tekrarı/çoklu listener kaynaklı çoğaltmayı bitirir
                    # ve her chunk'ta React re-render maliyetini azaltır.
                    if now - last_emit[node] >= 0.12:
                        last_emit[node] = now
                        shown_len[node] = len(display)
                        await session.emit({
                            "type": "token_snapshot", "agent": node,
                            "content": display, "timestamp": time.time(),
                        })

            elif kind == "on_chain_end":
                output = event.get("data", {}).get("output", {}) or {}

                if name == "moderator_dispatch":
                    if output.get("debate_status") == "failed":
                        await session.emit({
                            "type": "error",
                            "message": redact(output.get("error", "Hisse verisi doğrulanamadı.")),
                        })
                        await session.emit({"type": "complete"})
                        session.status = "failed"
                        return

                elif name in AGENTS:
                    args = output.get("arguments") or []
                    if args:
                        arg = args[0]
                        final_text = buffers.get(name, "").split("---METADATA---")[0].strip()
                        if not final_text and arg.get("status") != "failed":
                            # Akış parçası hiç gelmediyse (ör. fallback modeli
                            # ayrıştırılmış yanıtı tek seferde döndürdüyse)
                            # nihai metni yine de göster.
                            final_text = str(arg.get("spoken_text") or "").strip()
                        if final_text:
                            await session.emit({
                                "type": "token_snapshot", "agent": name,
                                "content": final_text, "timestamp": time.time(),
                            })
                        if arg.get("status") == "failed":
                            await session.emit({
                                "type": "agent_error",
                                "agent": name,
                                "message": redact(arg.get("error", "Ajan yanıt üretemedi.")),
                                "llm_meta": arg.get("llm_meta") or {},
                            })
                        await session.emit({
                            "type": "agent_complete", "agent": name, "data": arg,
                        })

                elif name == "moderator_route":
                    contradictions = output.get("contradictions", []) or []
                    topics = [
                        (c.get("topic") or c.get("claim_a") or "")
                        if isinstance(c, dict) else str(c)
                        for c in contradictions
                    ]
                    needs_round2 = any(
                        isinstance(c, dict) and c.get("requires_debate")
                        for c in contradictions
                    )
                    await session.emit({
                        "type": "contradictions",
                        "contradictions": contradictions,
                        "requires_debate": needs_round2,
                        "moderator_error": output.get("moderator_error", ""),
                    })
                    await session.emit({
                        "type": "round_complete", "round": 1,
                        "contradictions": topics,
                        "next": "round2" if needs_round2 else "synthesis",
                    })

                elif name == "round2":
                    await session.emit({
                        "type": "round2_complete",
                        "responses": output.get("second_round_responses", []),
                        "agents": output.get("round2_agents", []),
                        "status": output.get("round2_status"),
                        "errors": output.get("round2_errors", []),
                    })

                elif name == "synthesize":
                    synthesis = output.get("synthesis", {}) or {}
                    if synthesis.get("no_report"):
                        await session.emit({
                            "type": "error",
                            "message": redact(synthesis.get("error", "Rapor üretilemedi.")),
                        })
                    else:
                        dq = synthesis.get("data_quality") or {}
                        report_store.save(
                            session.user_id,
                            session.session_id,
                            {
                                "ticker": dq.get("symbol") or session.ticker,
                                "market": synthesis.get("market") or dq.get("market"),
                                "created_at": datetime.datetime.now(
                                    datetime.timezone.utc
                                ).isoformat(),
                                "synthesis": synthesis,
                            },
                        )
                        await session.emit({"type": "synthesis", "data": synthesis})

        await session.emit({"type": "complete"})
        session.status = "completed"

    except Exception as e:
        logger.error("debate_failed session=%s: %s", session.session_id, redact(e))
        await session.emit({"type": "error", "message": redact(e)})
        await session.emit({"type": "complete"})
        session.status = "failed"


def start(session, question: str) -> None:
    if session.task is None or session.task.done():
        session.task = asyncio.create_task(run_debate(session, question))
