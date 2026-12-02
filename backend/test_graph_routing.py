"""C1: geçersiz sembolde ajan/moderatör/sentez çalışmadığını mock'la kanıtlar.

Gerçek LLM/veri çağrısı yok; tüm düğümler sahte.
"""

import asyncio

import app.graph as G


BASE_STATE = {
    "ticker": "BTCUSDT",
    "user_question": "test",
    "current_round": 0,
    "max_rounds": 1,
    "arguments": [],
    "contradictions": [],
    "user_interrupts": [],
    "synthesis": None,
    "market_data_cache": {},
    "news_cache": {},
    "macro_cache": {},
    "debate_status": "pending",
    "session_id": "test",
    "start_timestamp": 0.0,
    "round_timings": {},
    "error": "",
}


def _patch(nodes):
    saved = {}
    for name, fn in nodes.items():
        saved[name] = getattr(G, name)
        setattr(G, name, fn)
    return saved


def _restore(saved):
    for name, fn in saved.items():
        setattr(G, name, fn)


def _agent_arg(name):
    return {
        "agent_name": name, "round": 1, "stance": "neutral",
        "main_thesis": "", "evidence": [], "confidence_self": 0.5,
        "tool_calls_made": [], "spoken_text": "", "response_to_opposing": "",
    }


def test_failed_dispatch_skips_everything():
    calls = []

    async def fake_dispatch(state):
        return {"debate_status": "failed", "error": "geçersiz sembol"}

    def make_agent(name):
        async def agent(state, config):
            calls.append(name)
            return {"arguments": [_agent_arg(name)]}
        return agent

    async def fake_route(state):
        calls.append("route")
        return {"contradictions": [], "current_round": 1}

    async def fake_synth(state):
        calls.append("synth")
        return {"synthesis": {}, "debate_status": "completed"}

    saved = _patch({
        "moderator_dispatch": fake_dispatch,
        "bull_agent": make_agent("bull"),
        "bear_agent": make_agent("bear"),
        "technical_agent": make_agent("technical"),
        "macro_agent": make_agent("macro"),
        "moderator_route": fake_route,
        "synthesize": fake_synth,
    })
    try:
        graph = G.build_debate_graph(None)
        asyncio.run(graph.ainvoke(dict(BASE_STATE)))
    finally:
        _restore(saved)

    assert calls == [], f"failed sembolde çalışan düğümler: {calls}"
    print("PASS failed_dispatch_skips_all_nodes")


def test_success_dispatch_runs_agents():
    calls = []

    async def fake_dispatch(state):
        return {"debate_status": "running", "ticker": "NVDA", "current_round": 1}

    def make_agent(name):
        async def agent(state, config):
            calls.append(name)
            return {"arguments": [_agent_arg(name)]}
        return agent

    async def fake_route(state):
        calls.append("route")
        return {"contradictions": [], "current_round": 1}

    async def fake_synth(state):
        calls.append("synth")
        return {"synthesis": {}, "debate_status": "completed"}

    saved = _patch({
        "moderator_dispatch": fake_dispatch,
        "bull_agent": make_agent("bull"),
        "bear_agent": make_agent("bear"),
        "technical_agent": make_agent("technical"),
        "macro_agent": make_agent("macro"),
        "moderator_route": fake_route,
        "synthesize": fake_synth,
    })
    try:
        graph = G.build_debate_graph(None)
        asyncio.run(graph.ainvoke(dict(BASE_STATE, ticker="NVDA")))
    finally:
        _restore(saved)

    assert sorted(c for c in calls if c != "route" and c != "synth") == [
        "bear", "bull", "macro", "technical"
    ], calls
    assert "route" in calls and "synth" in calls, calls
    print("PASS success_dispatch_runs_all_agents")


def main():
    test_failed_dispatch_skips_everything()
    test_success_dispatch_runs_agents()
    print("ALL GRAPH ROUTING TESTS PASSED")


if __name__ == "__main__":
    main()
