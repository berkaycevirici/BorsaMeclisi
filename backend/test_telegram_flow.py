"""Analiz tamamlanma → Telegram bildirim akışı (mock, ağ yok).

Not: Otomatik bildirim yalnızca Telegram bot akışında vardır
(run_debate_and_respond). Web/WebSocket analizleri otomatik Telegram
bildirimi göndermez; frontend'deki "Telegram'a Gönder" manuel tetikler.
"""

import asyncio

import app.graph as G
import app.telegram_bot as tb


SYNTHESIS = {
    "verdict": "BUY",
    "summary_one_line": "Test sentezi",
    "confidence_score": 61.5,
    "confidence_note": "Kalibre değil",
    "market": "NASDAQ",
    "convergence_points": [],
    "key_risk_factors": [],
    "what_to_watch": [],
    "data_quality": {"market": "NASDAQ", "sources": ["finnhub"]},
}


class FakeGraph:
    def __init__(self, synthesis=SYNTHESIS, raise_error=False):
        self.synthesis = synthesis
        self.raise_error = raise_error

    async def astream_events(self, *a, **k):
        yield {"event": "on_chain_end", "name": "bull",
               "data": {"output": {"arguments": []}}}
        if self.raise_error:
            raise RuntimeError("graph failure")
        yield {"event": "on_chain_end", "name": "synthesize",
               "data": {"output": {"synthesis": self.synthesis}}}


def run_flow(graph, send_impl):
    orig_build = G.build_debate_graph
    orig_send = tb.send_to_telegram
    G.build_debate_graph = lambda cp: graph
    tb.send_to_telegram = send_impl
    try:
        asyncio.run(tb.run_debate_and_respond("NVDA", "test-chat"))
    finally:
        G.build_debate_graph = orig_build
        tb.send_to_telegram = orig_send


def test_completion_triggers_one_notification():
    sent = []

    def fake_send(chat_id, text):
        sent.append((chat_id, text))
        return {"ok": True, "message_id": 1}

    run_flow(FakeGraph(), fake_send)

    assert len(sent) == 1, f"bildirim sayısı {len(sent)}"
    chat_id, text = sent[0]
    assert chat_id == "test-chat"
    assert "NVDA" in text
    assert "NASDAQ" in text  # piyasa bilgisi
    assert "Karar" in text
    assert "61.5" in text
    print("PASS completion_triggers_single_notification")


def test_no_synthesis_no_fake_message():
    sent = []
    run_flow(FakeGraph(synthesis=None), lambda c, t: sent.append(t) or {"ok": True})
    # synthesis yoksa hata/eksik mesajı bir kez gider; sahte analiz üretilmez
    assert len(sent) == 1
    assert "sentez" in sent[0].lower() or "hata" in sent[0].lower()
    print("PASS no_synthesis_no_fake_analysis")


def test_graph_error_does_not_crash_and_one_message():
    sent = []

    def fake_send(chat_id, text):
        sent.append(text)
        return {"ok": True}

    run_flow(FakeGraph(raise_error=True), fake_send)
    assert len(sent) == 1
    assert "hata" in sent[0].lower()
    print("PASS graph_error_graceful")


def test_telegram_api_error_does_not_crash():
    sent = []

    def failing_send(chat_id, text):
        sent.append(text)
        return {"ok": False, "status": 400, "error": "chat not found"}

    run_flow(FakeGraph(), failing_send)  # istisna fırlatmamalı
    assert len(sent) == 1
    print("PASS telegram_api_error_does_not_crash")


def test_format_includes_market():
    msg = tb.format_synthesis("THYAO.IS", {
        **SYNTHESIS, "market": "BIST",
        "data_quality": {"market": "BIST"},
    })
    assert "THYAO.IS" in msg
    assert "BIST" in msg
    assert "kalibre" in msg
    print("PASS format_includes_market")


def main():
    test_completion_triggers_one_notification()
    test_no_synthesis_no_fake_message()
    test_graph_error_does_not_crash_and_one_message()
    test_telegram_api_error_does_not_crash()
    test_format_includes_market()
    print("ALL TELEGRAM FLOW TESTS PASSED")


if __name__ == "__main__":
    main()
