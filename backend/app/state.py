from typing import TypedDict, Annotated, List, Literal
from operator import add


class Claim(TypedDict, total=False):
    claim: str
    topic: str
    metric: str
    value: str
    source: str
    as_of: str | None
    time_horizon: str
    uncertainty: str


class AgentArgument(TypedDict, total=False):
    """Bir ajanın bir round'daki argümanı"""
    agent_name: str                                  # "bull", "bear", vb.
    round: int                                       # 1, 2
    stance: Literal["bullish", "bearish", "neutral", "mixed"]
    time_horizon: str                                # short | medium | long
    main_thesis: str                                 # Ana iddia
    claims: List[dict]                               # yapılandırılmış iddialar
    evidence: List[str]                              # Destekleyici kanıtlar
    risks: List[str]
    confidence_self: float                           # 0.0-1.0
    data_limitations: List[str]
    tool_calls_made: List[str]                       # ["get_growth_metrics", ...]
    spoken_text: str                                 # Doğal konuşma metni
    response_to_opposing: str
    status: str                                      # success | failed
    error: str
    llm_meta: dict                                   # {model,key_index,attempts,fallback,duration_ms}


class Contradiction(TypedDict, total=False):
    contradiction_id: str
    topic: str
    agent_a: str
    claim_a: str
    agent_b: str
    claim_b: str
    reason: str
    evidence_a: List[str]
    evidence_b: List[str]
    time_horizon_a: str
    time_horizon_b: str
    severity: Literal["low", "medium", "high"]
    requires_debate: bool


class DebateState(TypedDict, total=False):
    """Ana tartışma durumu"""

    # === İnput ===
    ticker: str                                      # "NVDA", "META", vb.
    user_question: str                               # "Bu hisseyi alalım mı?"

    # === Kontrol ===
    current_round: int                               # 1
    max_rounds: int                                  # geriye dönük uyumluluk
    debate_status: Literal["pending", "running", "paused", "completed", "failed"]
    debate_phase: str                                # data|round1|moderator|round2|synthesis
    error: str

    # === Data ===
    arguments: Annotated[List[AgentArgument], add]  # round 1 (+ round 2 argümanları)
    agent_errors: Annotated[List[dict], add]        # başarısız ajan kayıtları
    contradictions: List[dict]                        # yapılandırılmış çelişkiler
    moderator_error: str
    second_round_responses: Annotated[List[dict], add]
    round2_agents: List[str]
    round2_status: str                               # completed|partial|skipped
    round2_errors: List[str]
    user_interrupts: Annotated[List[dict], add]     # [{target, message, timestamp}]
    synthesis: dict | None                           # Final rapor

    # === Cache / veri ===
    market_data_cache: dict                          # {ticker: {...}}
    news_cache: dict                                 # {ticker: [...]}
    macro_cache: dict                                # {...}
    market_snapshot: dict                            # merkezi veri katmanı snapshot'ı

    # === Meta ===
    session_id: str                                  # WebSocket session UUID
    start_timestamp: float                           # Unix timestamp
    round_timings: dict                              # {1: elapsed_sec, ...}
