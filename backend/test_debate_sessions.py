"""Oturum deposu ve bağlantıdan bağımsız akış testleri (ağ/LLM yok)."""

import asyncio
import atexit
import os
import pathlib

# Gerçek borsa.db'ye dokunmamak için geçici veritabanı
DB_FILE = "test_debate_sessions.db"
os.environ["DATABASE_URL"] = f"sqlite:///./{DB_FILE}"
atexit.register(lambda: pathlib.Path(DB_FILE).unlink(missing_ok=True))

from app import debate_sessions, debate_runner  # noqa: E402


def test_emit_replay_and_completion():
    async def go():
        debate_sessions.clear()
        session, created = await debate_sessions.get_or_create("s1", "user-1", "TSLA")
        assert created

        snapshot, q1 = await session.attach()
        assert snapshot == []

        await session.emit({"type": "phase", "phase": "round1"})
        idx, event = await q1.get()
        assert idx == 0 and event["phase"] == "round1"

        # Yeniden bağlanan istemci: geçmiş + yeni olaylar
        snapshot2, q2 = await session.attach()
        assert len(snapshot2) == 1
        await session.emit({"type": "complete"})
        idx2, event2 = await q2.get()
        assert idx2 == 1 and event2["type"] == "complete"

        session.detach(q1)
        session.detach(q2)
    asyncio.run(go())
    print("PASS session_replay_and_completion")


def test_same_session_different_user():
    async def go():
        debate_sessions.clear()
        s1, created1 = await debate_sessions.get_or_create("s2", "user-A", "NVDA")
        s2, created2 = await debate_sessions.get_or_create("s2", "user-B", "NVDA")
        assert created1 is True and created2 is False
        assert s2.user_id == "user-A"  # handler user mismatch'te bağlantıyı reddeder
        assert s1 is s2
    asyncio.run(go())
    print("PASS session_user_binding")


class _FakeGraph:
    async def astream_events(self, state, config, version="v2"):
        yield {"event": "on_chain_start", "name": "bull",
               "metadata": {"langgraph_node": "bull"}, "tags": []}
        yield {"event": "on_chain_end", "name": "bull", "data": {"output": {
            "arguments": [{"agent_name": "bull", "round": 1, "status": "success",
                           "stance": "bullish", "main_thesis": "t", "evidence": [],
                           "confidence_self": 0.6, "spoken_text": "x"}]}}}
        yield {"event": "on_chain_end", "name": "synthesize", "data": {"output": {
            "synthesis": {"verdict": "HOLD", "summary_one_line": "s",
                          "data_quality": {"symbol": "TSLA", "market": "NASDAQ"}}}}}


def test_runner_continues_without_websocket():
    async def go():
        debate_sessions.clear()
        session, _ = await debate_sessions.get_or_create("s3", "user-1", "TSLA")
        orig = debate_runner.build_debate_graph
        debate_runner.build_debate_graph = lambda cp: _FakeGraph()
        try:
            # Hiçbir WebSocket/abone yok: analiz yine de tamamlanmalı
            await debate_runner.run_debate(session)
        finally:
            debate_runner.build_debate_graph = orig

        types = [e["type"] for e in session.events]
        assert "agent_complete" in types
        assert "synthesis" in types
        assert types[-1] == "complete"
        assert session.status == "completed"

        # Sonradan bağlanan istemci tüm olayları replay edebilir
        snapshot, q = await session.attach()
        assert len(snapshot) == len(session.events)
        assert snapshot[-1]["type"] == "complete"
        session.detach(q)
    asyncio.run(go())
    print("PASS runner_continues_without_websocket")


def main():
    test_emit_replay_and_completion()
    test_same_session_different_user()
    test_runner_continues_without_websocket()
    print("ALL DEBATE SESSION TESTS PASSED")


if __name__ == "__main__":
    main()
