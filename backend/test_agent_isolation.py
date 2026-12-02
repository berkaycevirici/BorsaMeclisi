"""Ajan izolasyonu: bir ajanın hatası diğerlerini durdurmamalı (mock, ağsız)."""

import asyncio
import json

import app.agents as agents
import app.graph as G


SNAPSHOT = {
    "tool_outputs": {
        "get_growth_metrics": {"revenue_growth_yoy": 0.1},
        "get_analyst_consensus": {"recommendation_key": "none"},
        "get_positive_catalysts": [],
        "get_balance_sheet_risks": {},
        "get_valuation_vs_sector": {},
        "get_recent_red_flags": [],
        "get_price_data": {"current_price": 10.0},
        "compute_technical_indicators": {"rsi_14": 50},
        "get_macro_indicators": {"values": {}, "is_fallback": False},
        "get_sector_context": {},
    },
    "data_quality": {"price": {"is_fallback": False}, "missing_fields": [], "errors": []},
}

STATE = {
    "ticker": "TSLA", "user_question": "q", "current_round": 1,
    "arguments": [], "user_interrupts": [], "market_snapshot": SNAPSHOT,
}


class Resp:
    def __init__(self, content):
        self.content = content


def ok_response(agent):
    payload = {
        "stance": "bullish",
        "main_thesis": f"{agent} thesis",
        "evidence": ["e1"], "confidence_self": 0.6,
        "spoken_text": "ok",
    }
    return Resp("konuşma\n---METADATA---" + json.dumps(payload))


def patch_llm(fail_tags):
    calls = []

    async def fake(messages, *, temperature=0.2, streaming=False, config=None, tag="llm", **kwargs):
        calls.append(tag)
        if tag in fail_tags:
            raise RuntimeError("400 API_KEY_INVALID")
        return ok_response(tag)

    agents.llm_manager.ainvoke = fake
    return calls


async def run_agents():
    return await asyncio.gather(
        agents.bull_agent(STATE, None),
        agents.bear_agent(STATE, None),
        agents.technical_agent(STATE, None),
        agents.macro_agent(STATE, None),
    )


def check_scenario(failed):
    calls = patch_llm({failed})
    results = asyncio.run(run_agents())
    by_agent = {}
    for res in results:
        arg = res["arguments"][0]
        by_agent[arg["agent_name"]] = res
    assert by_agent[failed]["arguments"][0]["status"] == "failed"
    assert by_agent[failed]["agent_errors"][0]["agent"] == failed
    for name in ("bull", "bear", "technical", "macro"):
        if name != failed:
            assert by_agent[name]["arguments"][0]["status"] == "success", name
    assert set(calls) == {"bull", "bear", "technical", "macro"}


def test_macro_failure_does_not_stop_others():
    check_scenario("macro")
    print("PASS macro_failure_isolated")


def test_technical_failure_does_not_stop_others():
    check_scenario("technical")
    print("PASS technical_failure_isolated")


def test_all_success():
    patch_llm(set())
    results = asyncio.run(run_agents())
    assert all(r["arguments"][0]["status"] == "success" for r in results)
    print("PASS all_agents_success")


def test_graph_continues_after_macro_failure():
    patch_llm({"macro"})

    async def dispatch(state):
        return {"debate_status": "running", "ticker": "TSLA",
                "market_snapshot": SNAPSHOT, "current_round": 1}

    async def route(state):
        return {"contradictions": [], "moderator_error": ""}

    synth_calls = []

    async def synth(state):
        synth_calls.append(state)
        return {"synthesis": {"ok": True}, "debate_status": "completed"}

    saved = {}
    for name, fn in {
        "moderator_dispatch": dispatch,
        "bull_agent": agents.bull_agent,
        "bear_agent": agents.bear_agent,
        "technical_agent": agents.technical_agent,
        "macro_agent": agents.macro_agent,
        "moderator_route": route,
        "synthesize": synth,
    }.items():
        saved[name] = getattr(G, name)
        setattr(G, name, fn)
    try:
        graph = G.build_debate_graph(None)
        base = {
            "ticker": "TSLA", "user_question": "q", "current_round": 0,
            "max_rounds": 3, "arguments": [], "agent_errors": [],
            "contradictions": [], "user_interrupts": [], "synthesis": None,
            "market_data_cache": {}, "news_cache": {}, "macro_cache": {},
            "market_snapshot": SNAPSHOT, "debate_status": "pending",
            "session_id": "t", "start_timestamp": 0.0, "round_timings": {}, "error": "",
        }
        out = asyncio.run(graph.ainvoke(base))
    finally:
        for name, fn in saved.items():
            setattr(G, name, fn)

    assert synth_calls, "sentez Macro hatasına rağmen çalışmalı"
    args = out.get("arguments", [])
    statuses = {(a.get("agent_name"), a.get("status")) for a in args}
    assert ("macro", "failed") in statuses
    assert ("bull", "success") in statuses
    assert ("bear", "success") in statuses
    assert ("technical", "success") in statuses
    assert out.get("agent_errors"), "ajan hatası state'e yazılmalı"
    print("PASS graph_continues_after_macro_failure")


def main():
    test_macro_failure_does_not_stop_others()
    test_technical_failure_does_not_stop_others()
    test_all_success()
    test_graph_continues_after_macro_failure()
    print("ALL AGENT ISOLATION TESTS PASSED")


if __name__ == "__main__":
    main()
