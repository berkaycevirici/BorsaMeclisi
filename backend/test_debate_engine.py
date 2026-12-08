"""Tartışma motoru testleri — tamamı mock, gerçek LLM/ağ çağrısı yok."""

import asyncio
import json
import types

import app.graph as G
import app.moderator as mod
import app.agents as agents


class Resp:
    def __init__(self, content):
        self.content = content


def A(agent, stance="bullish", thesis="", evidence=None, claims=None):
    return {
        "agent_name": agent, "round": 1, "stance": stance,
        "time_horizon": "medium", "main_thesis": thesis or f"{agent} thesis",
        "claims": claims or [], "evidence": evidence or [],
        "risks": [], "confidence_self": 0.6, "data_limitations": [],
        "tool_calls_made": [], "spoken_text": "", "response_to_opposing": "",
    }


SNAPSHOT = {
    "tool_outputs": {
        "get_growth_metrics": {"revenue_growth_yoy": 0.1},
        "get_analyst_consensus": {"recommendation_key": "none"},
        "get_positive_catalysts": [],
        "get_balance_sheet_risks": {},
        "get_valuation_vs_sector": {},
        "get_recent_red_flags": [],
        "get_price_data": {"current_price": 10.0},
        "compute_technical_indicators": {},
        "get_macro_indicators": {"values": {}, "is_fallback": True},
        "get_sector_context": {},
    },
    "data_quality": {"price": {"is_fallback": False}, "missing_fields": [], "errors": []},
}


# ---------------------------------------------------------------- round 1

class FakeTool:
    def __init__(self, name):
        self.name = name

    def invoke(self, *a, **k):
        raise AssertionError("snapshot varken sağlayıcı çağrılmamalı")


def test_round1_independent_and_shared_snapshot():
    state = {
        "ticker": "NVDA", "current_round": 1, "arguments": [],
        "user_interrupts": [], "user_question": "q", "market_snapshot": SNAPSHOT,
    }
    tools = [FakeTool("get_growth_metrics")]
    msgs, used = asyncio.run(
        agents.create_agent_prompt("bull", "SYS", tools, 0.7, state))
    user = msgs[1]["content"]
    assert "Diğer ajanların" not in user
    assert "revenue_growth_yoy" in user
    assert used == ["get_growth_metrics"]
    print("PASS round1_independent_shared_snapshot")


# ---------------------------------------------------------------- moderator

def _patch_llm(payload):
    fake = Resp(json.dumps(payload))
    orig = mod.llm_manager.ainvoke
    mod.llm_manager.ainvoke = lambda *a, **k: _async(fake)
    return orig


def _async(value):
    async def _inner(*a, **k):
        return value
    return _inner()


def test_moderator_structured_contradictions():
    args = [A("bull", "bullish", "rev+"), A("bear", "bearish", "rev-"),
            A("technical", "neutral"), A("macro", "mixed")]
    payload = {"contradictions": [{
        "contradiction_id": "X", "topic": "Revenue growth",
        "agent_a": "bull", "claim_a": "accelerating",
        "agent_b": "bear", "claim_b": "slowing",
        "reason": "same metric different read", "evidence_a": ["eg"],
        "evidence_b": ["eb"], "severity": "high", "requires_debate": True,
    }, "legacy string"]}
    state = {"arguments": args, "current_round": 1, "market_snapshot": SNAPSHOT}
    orig = _patch_llm(payload)
    try:
        out = asyncio.run(mod.moderator_route(state))
    finally:
        mod.llm_manager.ainvoke = orig
    cs = out["contradictions"]
    assert cs[0]["contradiction_id"] == "C1" and cs[0]["requires_debate"] is True
    assert cs[0]["agent_a"] == "bull" and cs[0]["agent_b"] == "bear"
    assert cs[1]["requires_debate"] is False  # legacy string tetiklemez
    assert out["moderator_error"] == ""
    print("PASS moderator_structured_contradictions")


def test_moderator_no_contradiction_and_horizon():
    args = [A("bull"), A("bear", "bearish"), A("technical"), A("macro")]
    payload = {"contradictions": [{
        "topic": "time horizon difference", "agent_a": "bull", "claim_a": "long-term growth",
        "agent_b": "technical", "claim_b": "short-term weakness",
        "time_horizon_a": "long", "time_horizon_b": "short",
        "severity": "low", "requires_debate": False,
    }]}
    state = {"arguments": args, "current_round": 1, "market_snapshot": SNAPSHOT}
    orig = _patch_llm(payload)
    try:
        out = asyncio.run(mod.moderator_route(state))
    finally:
        mod.llm_manager.ainvoke = orig
    assert len(out["contradictions"]) == 1
    assert out["contradictions"][0]["requires_debate"] is False
    print("PASS moderator_horizon_not_auto_debate")


def test_route_after_moderator():
    assert G.route_after_moderator({"contradictions": [], "moderator_error": ""}) == "synthesize"
    assert G.route_after_moderator({
        "contradictions": [{"requires_debate": True}], "moderator_error": ""}) == "round2"
    assert G.route_after_moderator({
        "contradictions": [{"requires_debate": False}], "moderator_error": ""}) == "synthesize"
    assert G.route_after_moderator({
        "contradictions": [{"requires_debate": True}], "moderator_error": "x"}) == "synthesize"
    print("PASS route_after_moderator")


# ---------------------------------------------------------------- round 2

def test_targeted_round2_only_relevant_agents():
    calls = []

    async def fake_runner(agent, state, contradictions, config=None):
        calls.append(agent)
        return {"agent": agent, "contradiction_ids": ["C1"],
                "position_changed": agent == "bull", "revised_position": "r"}

    orig = mod.run_round2_agent
    mod.run_round2_agent = fake_runner
    state = {"arguments": [A("bull"), A("bear"), A("technical"), A("macro")],
             "contradictions": [{"contradiction_id": "C1", "agent_a": "bull",
                                 "agent_b": "bear", "requires_debate": True}],
             "market_snapshot": SNAPSHOT, "ticker": "NVDA"}
    try:
        out = asyncio.run(mod.targeted_round2(state, None))
    finally:
        mod.run_round2_agent = orig

    assert calls == ["bull", "bear"], calls
    assert out["round2_agents"] == ["bull", "bear"]
    assert out["round2_status"] == "completed"
    assert len(out["second_round_responses"]) == 2
    print("PASS targeted_round2_only_relevant_agents")


def test_round2_error_keeps_round1():
    async def fake_runner(agent, state, contradictions, config=None):
        if agent == "bear":
            raise RuntimeError("llm down")
        return {"agent": agent, "contradiction_ids": ["C1"], "position_changed": False}

    orig = mod.run_round2_agent
    mod.run_round2_agent = fake_runner
    args = [A("bull"), A("bear")]
    state = {"arguments": args,
             "contradictions": [{"contradiction_id": "C1", "agent_a": "bull",
                                 "agent_b": "bear", "requires_debate": True}],
             "market_snapshot": SNAPSHOT, "ticker": "NVDA"}
    try:
        out = asyncio.run(mod.targeted_round2(state, None))
    finally:
        mod.run_round2_agent = orig

    assert out["round2_status"] == "partial"
    assert out["round2_agents"] == ["bull", "bear"]
    assert len(out["second_round_responses"]) == 1  # yalnız gerçek yanıt
    assert out["round2_errors"] and "bear" in out["round2_errors"][0]
    assert state["arguments"] == args  # ilk tur korunur
    print("PASS round2_error_keeps_round1")


def test_round2_prompt_and_parse():
    captured = {}

    def fake_invoke(messages, **kw):
        captured["messages"] = messages
        payload = {
            "contradiction_ids": ["C1"], "responding_to": ["bear"],
            "original_position": "old", "counter_argument": "counter",
            "supporting_evidence": [{"metric": "revenueGrowth", "value": "0.1"}],
            "revised_position": "new", "position_changed": True,
            "reasoning": "evidence", "confidence_self": 0.7,
            "data_limitations": [], "spoken_text": "ok",
        }
        return _async(Resp("konuşma\n---METADATA---" + json.dumps(payload)))

    orig = agents.llm_manager.ainvoke
    agents.llm_manager.ainvoke = fake_invoke
    state = {"ticker": "NVDA", "arguments": [A("bull", evidence=["e"])],
             "market_snapshot": SNAPSHOT, "user_question": "q"}
    contradictions = [{"contradiction_id": "C1", "agent_a": "bull", "agent_b": "bear",
                       "topic": "rev", "claim_a": "up", "claim_b": "down",
                       "evidence_a": ["ea"], "evidence_b": ["eb"],
                       "reason": "r", "severity": "high", "requires_debate": True}]
    try:
        out = asyncio.run(agents.run_round2_agent("bull", state, contradictions, None))
    finally:
        agents.llm_manager.ainvoke = orig

    user = captured["messages"][1]["content"]
    assert "SANA YÖNELTİLEN ÇELİŞKİLER" in user
    assert "down" in user and "eb" in user
    assert out["position_changed"] is True
    assert out["revised_position"] == "new"
    assert out["responding_to"] == ["bear"]
    print("PASS round2_prompt_and_parse")


# ---------------------------------------------------------------- graph

def _graph_harness(contradictions, round2_calls):
    async def fake_dispatch(state):
        return {"debate_status": "running", "ticker": "NVDA", "market_snapshot": SNAPSHOT}

    def make_agent(name):
        async def agent(state, config):
            return {"arguments": [A(name)]}
        return agent

    async def fake_route(state):
        return {"contradictions": contradictions, "moderator_error": ""}

    async def fake_round2(state, config=None):
        round2_calls.append(True)
        return {"second_round_responses": [{"agent": "bull", "position_changed": True}],
                "round2_agents": ["bull"], "round2_status": "completed"}

    async def fake_synth(state):
        return {"synthesis": {"ok": True}, "debate_status": "completed"}

    for name, fn in {
        "moderator_dispatch": fake_dispatch,
        "bull_agent": make_agent("bull"), "bear_agent": make_agent("bear"),
        "technical_agent": make_agent("technical"), "macro_agent": make_agent("macro"),
        "moderator_route": fake_route, "targeted_round2": fake_round2,
        "synthesize": fake_synth,
    }.items():
        setattr(G, name, fn)


def _base_state():
    return {"ticker": "NVDA", "user_question": "q", "current_round": 0,
            "max_rounds": 1, "arguments": [], "contradictions": [],
            "user_interrupts": [], "synthesis": None, "market_data_cache": {},
            "news_cache": {}, "macro_cache": {}, "market_snapshot": SNAPSHOT,
            "debate_status": "pending", "session_id": "t", "start_timestamp": 0.0,
            "round_timings": {}, "error": ""}


def _run_graph():
    graph = G.build_debate_graph(None)
    return asyncio.run(graph.ainvoke(_base_state()))


def test_graph_skips_round2_without_debate():
    calls = []
    _graph_harness([{"contradiction_id": "C1", "agent_a": "bull", "agent_b": "bear",
                     "requires_debate": False}], calls)
    out = _run_graph()
    assert calls == [], "gereksiz ikinci tur çalıştı"
    assert out["synthesis"] == {"ok": True}
    print("PASS graph_skips_round2_without_debate")


def test_graph_runs_round2_with_contradiction():
    calls = []
    _graph_harness([{"contradiction_id": "C1", "agent_a": "bull", "agent_b": "bear",
                     "requires_debate": True}], calls)
    out = _run_graph()
    assert calls == [True]
    assert out["synthesis"] == {"ok": True}
    print("PASS graph_runs_round2_with_contradiction")


# ---------------------------------------------------------------- synthesis

def test_synthesis_merges_rounds():
    payload = {
        "verdict": "HOLD", "summary_one_line": "s", "convergence_points": ["c1"],
        "divergence_points": ["d1"], "key_supporting_arguments": [],
        "key_risk_factors": [], "what_to_watch": [],
        "disclaimer": "x",
    }
    state = {
        "arguments": [A("bull", "bullish", "bull-thesis"), A("bear", "bearish", "bear-thesis"),
                      A("technical"), A("macro")],
        "contradictions": [{"contradiction_id": "C1", "topic": "rev",
                            "agent_a": "bull", "claim_a": "up", "agent_b": "bear",
                            "claim_b": "down", "requires_debate": True,
                            "resolution_status": "position_updated"}],
        "second_round_responses": [{"agent": "bull", "contradiction_ids": ["C1"],
                                    "position_changed": True}],
        "round2_status": "completed", "round2_errors": [],
        "market_snapshot": {"market": "NASDAQ",
                            "data_quality": {"sources": ["finnhub"], "price": {},
                                             "missing_fields": [], "errors": [],
                                             "market": "NASDAQ"},
                            "financial_metrics": {
                                "free_cash_flow": 123.0, "operating_cash_flow": 130.0,
                                "capex": 7.0, "currency": "USD", "as_of": "2025-01-31",
                                "source": "SEC EDGAR XBRL",
                            },
                            "filings": {"available": True, "source": "SEC EDGAR",
                                        "as_of": "2025-02-20", "errors": [],
                                        "items": [{"type": "10-K", "filed_at": "2025-02-20"}]}},
    }
    orig = _patch_llm(payload)
    try:
        out = asyncio.run(mod.synthesize(state))
    finally:
        mod.llm_manager.ainvoke = orig
    s = out["synthesis"]
    assert s["round2_performed"] is True
    assert len(s["first_round_arguments"]) == 4
    assert len(s["second_round_responses"]) == 1
    assert s["contradictions"][0]["resolution_status"] == "position_updated"
    assert s["unresolved_contradictions"] == []
    assert s["report_sections"]["bull_case"] == "bull-thesis"
    for key in ("overall", "bull_case", "bear_case", "technical_view",
                "macro_view", "contradictions", "second_round", "convergence",
                "divergence", "risks", "data_quality", "conclusion"):
        assert key in s["report_sections"], key
    assert "Kalibre" in s["confidence_note"]
    assert s["market"] == "NASDAQ"
    assert s["filings_meta"]["available"] is True
    assert s["filings_meta"]["source"] == "SEC EDGAR"
    assert s["financial_metrics"]["free_cash_flow"] == 123.0
    assert s["financial_metrics"]["as_of"] == "2025-01-31"
    print("PASS synthesis_merges_rounds")


def test_synthesis_bist_kap_unavailable_meta():
    payload = {"verdict": "HOLD", "summary_one_line": "s", "convergence_points": [],
               "divergence_points": [], "key_supporting_arguments": [],
               "key_risk_factors": [], "what_to_watch": [], "disclaimer": "x"}
    state = {
        "arguments": [A("bull"), A("bear"), A("technical"), A("macro")],
        "contradictions": [], "second_round_responses": [],
        "round2_status": "skipped",
        "market_snapshot": {
            "market": "BIST",
            "data_quality": {"market": "BIST", "missing_fields": ["filings"],
                             "errors": [], "price": {}},
            "filings": {"available": False, "source": "KAP",
                        "reason": "KAP_API_URL tanımlı değil", "as_of": None,
                        "errors": ["no_api"], "items": []},
        },
    }
    orig = _patch_llm(payload)
    try:
        out = asyncio.run(mod.synthesize(state))
    finally:
        mod.llm_manager.ainvoke = orig
    s = out["synthesis"]
    assert s["market"] == "BIST"
    assert s["filings_meta"]["available"] is False
    assert "KAP_API_URL" in s["filings_meta"]["reason"]
    assert s["filings"] == []
    print("PASS synthesis_bist_kap_unavailable_meta")


def test_synthesis_no_round2_note():
    payload = {"verdict": "HOLD", "summary_one_line": "s", "convergence_points": [],
               "divergence_points": [], "key_supporting_arguments": [],
               "key_risk_factors": [], "what_to_watch": [], "disclaimer": "x"}
    state = {"arguments": [A("bull"), A("bear"), A("technical"), A("macro")],
             "contradictions": [], "second_round_responses": [],
             "round2_status": "skipped", "market_snapshot": {"data_quality": {}}}
    orig = _patch_llm(payload)
    try:
        out = asyncio.run(mod.synthesize(state))
    finally:
        mod.llm_manager.ainvoke = orig
    s = out["synthesis"]
    assert s["round2_performed"] is False
    assert "yapılmadı" in s["round2_note"]
    print("PASS synthesis_no_round2_note")


# ---------------------------------------------------------------- confidence

def _conf(args, snapshot=None, contradictions=None, responses=None, status="skipped"):
    state = {"arguments": args, "contradictions": contradictions or [],
             "second_round_responses": responses or [], "round2_status": status}
    if snapshot is not None:
        state["market_snapshot"] = snapshot
    return mod.compute_confidence_breakdown(state)


def test_confidence_rules():
    consensus = _conf([A("bull", "bullish"), A("bear", "bullish"),
                       A("technical", "bullish"), A("macro", "bullish")])
    assert consensus["score"] <= 40, consensus["score"]

    good_snap = {"data_quality": {"missing_fields": [], "fallback_used": False,
                                  "price": {"is_stale": False}, "errors": []}}
    weak_snap = {"data_quality": {"missing_fields": ["live_price", "news", "macro"],
                                  "fallback_used": True,
                                  "price": {"is_stale": True}, "errors": ["e"]}}
    rich = [A("bull", evidence=["a", "b", "c"], claims=[{"x": 1}, {"y": 2}]),
            A("bear", "bearish", evidence=["a", "b", "c"], claims=[{"x": 1}]),
            A("technical", evidence=["a", "b", "c"]),
            A("macro", evidence=["a", "b", "c"])]
    good = _conf(rich, good_snap)
    weak = _conf(rich, weak_snap)
    assert good["score"] > weak["score"]

    con = [{"contradiction_id": "C1", "requires_debate": True}]
    unresolved = _conf(rich, good_snap, con, [], "failed")
    resolved = _conf(rich, good_snap, con,
                     [{"agent": "bull", "contradiction_ids": ["C1"],
                       "position_changed": True}], "completed")
    assert resolved["score"] > unresolved["score"]
    assert "olasılık değildir" in good["method"]
    print("PASS confidence_rules")


def main():
    test_round1_independent_and_shared_snapshot()
    test_moderator_structured_contradictions()
    test_moderator_no_contradiction_and_horizon()
    test_route_after_moderator()
    test_targeted_round2_only_relevant_agents()
    test_round2_error_keeps_round1()
    test_round2_prompt_and_parse()
    test_graph_skips_round2_without_debate()
    test_graph_runs_round2_with_contradiction()
    test_synthesis_merges_rounds()
    test_synthesis_no_round2_note()
    test_synthesis_bist_kap_unavailable_meta()
    test_confidence_rules()
    print("ALL DEBATE ENGINE TESTS PASSED")


if __name__ == "__main__":
    main()
