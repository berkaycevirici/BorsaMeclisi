from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from typing import Literal

from .state import DebateState
from .agents import bull_agent, bear_agent, technical_agent, macro_agent
from .moderator import moderator_dispatch, moderator_route, synthesize, targeted_round2

def route_after_dispatch(state: DebateState):
    """Sembol doğrulanamadıysa hiçbir ajan/moderatör/sentez çalıştırma."""
    if state.get("debate_status") == "failed":
        return END
    return ["bull", "bear", "technical", "macro"]


def route_after_moderator(state: DebateState) -> Literal["round2", "synthesize"]:
    """Yalnızca gerçek, tartışma gerektiren çelişki varsa ikinci tura geç."""
    if state.get("moderator_error"):
        return "synthesize"
    if any(
        isinstance(c, dict) and c.get("requires_debate")
        for c in state.get("contradictions", [])
    ):
        return "round2"
    return "synthesize"

def build_debate_graph(checkpointer=None):
    graph = StateGraph(DebateState)
    
    # === DÜĞÜMLER ===
    graph.add_node("moderator_dispatch", moderator_dispatch)
    graph.add_node("bull", bull_agent)
    graph.add_node("bear", bear_agent)
    graph.add_node("technical", technical_agent)
    graph.add_node("macro", macro_agent)
    graph.add_node("moderator_route", moderator_route)
    graph.add_node("round2", targeted_round2)
    graph.add_node("synthesize", synthesize)
    
    # === KENARLAR ===
    graph.add_edge(START, "moderator_dispatch")
    
    # Doğrulama başarısızsa END; değilse 4 ajana fan-out
    graph.add_conditional_edges(
        "moderator_dispatch",
        route_after_dispatch,
    )
    
    # Fan-in
    graph.add_edge(["bull", "bear", "technical", "macro"], "moderator_route")
    
    # Gerçek çelişki varsa hedefli ikinci tur, yoksa doğrudan sentez
    graph.add_conditional_edges(
        "moderator_route",
        route_after_moderator,
        {"round2": "round2", "synthesize": "synthesize"},
    )
    graph.add_edge("round2", "synthesize")

    graph.add_edge("synthesize", END)
    
    return graph.compile(
        checkpointer=checkpointer
    )
