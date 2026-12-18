export interface Claim {
  claim?: string;
  topic?: string;
  metric?: string;
  value?: string;
  source?: string;
  as_of?: string | null;
  time_horizon?: string;
  uncertainty?: string;
}

export interface AgentArgument {
  agent_name: string;
  round: number;
  stance: "bullish" | "bearish" | "neutral" | "mixed";
  time_horizon?: string;
  main_thesis: string;
  claims?: Claim[];
  evidence: string[];
  risks?: string[];
  confidence_self: number;
  data_limitations?: string[];
  tool_calls_made: string[];
  spoken_text: string;
  response_to_opposing: string;
  status?: "success" | "failed";
  error?: string;
  llm_meta?: {
    model?: string | null;
    key_index?: number | null;
    attempts?: number;
    fallback?: boolean;
    duration_ms?: number;
    error_category?: string | null;
  };
}

export interface Contradiction {
  contradiction_id: string;
  topic: string;
  agent_a?: string | null;
  claim_a?: string;
  agent_b?: string | null;
  claim_b?: string;
  reason?: string;
  evidence_a?: string[];
  evidence_b?: string[];
  time_horizon_a?: string;
  time_horizon_b?: string;
  severity?: "low" | "medium" | "high";
  requires_debate?: boolean;
  resolution_status?: "position_updated" | "maintained" | "not_debated";
}

export interface Round2Response {
  agent: string;
  round?: number;
  responding_to?: string[];
  contradiction_ids?: string[];
  original_position?: string;
  counter_argument?: string;
  supporting_evidence?: Array<Record<string, unknown>>;
  revised_position?: string;
  position_changed?: boolean;
  reasoning?: string;
  confidence?: number;
  data_limitations?: string[];
  spoken_text?: string;
}

export interface AgentState {
  currentText: string;
  tokens: string[];
  isStreaming: boolean;
  isFinalizing?: boolean;
  isPaused: boolean;
  confidence: number;
  finalArgument: AgentArgument | null;
  error?: string;
}

export interface PriceInfo {
  value?: number | null;
  last_close?: number | null;
  kind?: "live" | "last_close" | null;
  is_fallback?: boolean;
  is_stale?: boolean;
  source?: string | null;
  as_of?: string | null;
  currency?: string;
}

export interface DataQuality {
  snapshot_id?: string;
  sources?: string[];
  last_updated?: Record<string, string | null>;
  price?: PriceInfo;
  missing_fields?: string[];
  fallback_used?: boolean;
  stale_warnings?: string[];
  errors?: string[];
}

export interface FilingItem {
  type?: string;
  title?: string;
  company?: string;
  filed_at?: string | null;
  period?: string | null;
  url?: string | null;
  source?: string;
}

export interface Synthesis {
  verdict: "BUY" | "HOLD" | "SELL" | "WAIT";
  user_interrupts?: Array<{ target: string; message: string }>;
  user_objections_response?: string;
  synthesis_fallback?: boolean;
  data_quality?: DataQuality;
  financial_metrics?: {
    free_cash_flow?: number | null;
    operating_cash_flow?: number | null;
    capex?: number | null;
    currency?: string;
    as_of?: string | null;
    filed_at?: string | null;
    source?: string;
    method?: string;
    reason?: string;
    is_fallback?: boolean;
  };
  data_sources?: string[];
  price_info?: PriceInfo;
  filings?: FilingItem[];
  filings_meta?: {
    available?: boolean;
    source?: string | null;
    reason?: string | null;
    as_of?: string | null;
    errors?: string[];
  };
  market?: string;
  first_round_arguments?: AgentArgument[];
  second_round_responses?: Round2Response[];
  round2_performed?: boolean;
  round2_status?: string;
  round2_note?: string;
  agent_status?: Record<string, string>;
  failed_agents?: string[];
  no_report?: boolean;
  contradictions?: Contradiction[];
  unresolved_contradictions?: Contradiction[];
  confidence_breakdown?: {
    score: number;
    components?: Record<string, number>;
    method?: string;
    note?: string;
  };
  confidence_note?: string;
  bull_case?: string;
  bear_case?: string;
  technical_view?: string;
  macro_view?: string;
  resolved_points?: string[];
  unresolved_points?: string[];
  data_limitations?: string[];
  confidence_score: number;
  summary_one_line: string;
  convergence_points: string[];
  divergence_points: string[];
  key_supporting_arguments: Array<{ agent: string; point: string }>;
  key_risk_factors: Array<{ agent: string; point: string }>;
  what_to_watch: string[];
  disclaimer: string;
}

export interface PortfolioItem {
  ticker: string;
  quantity: number;
  avg_price: number;
  currency: string;
  added_at: string;
}

export interface ManipulationResult {
  risk_score: number;
  risk_level: string;
  volume_spike_ratio: number;
  price_change_1d_pct: number;
  price_change_5d_pct: number;
  volatility_20d_pct: number;
  flags: string[];
  error?: string;
}

export interface DebateStore {
  ticker: string;
  status: "idle" | "connecting" | "debating" | "synthesizing" | "complete";
  currentRound: number;
  maxRounds: number;
  agents: {
    bull: AgentState;
    bear: AgentState;
    technical: AgentState;
    macro: AgentState;
  };
  moderator: {
    contradictions: string[];
    roundStatus: string;
  };
  synthesis: Synthesis | null;
  userInterrupts: Array<{ target: string; message: string; timestamp: number }>;
  error: string | null;
  phase: string;
  sessionId: string;
  contradictions: Contradiction[];
  round2: Record<string, Round2Response>;
  round2Agents: string[];
  round2Status: string;

  startDebate: (ticker: string) => void;
  appendToken: (agent: string, token: string) => void;
  clearAgent: (agent: string) => void;
  completeAgent: (agent: string, data: AgentArgument) => void;
  completeRound: (round: number, contradictions: string[], requiresDebate?: boolean) => void;
  setPhase: (phase: string) => void;
  setSessionId: (id: string) => void;
  setAgentError: (agent: string, message: string) => void;
  setAgentFinalizing: (agent: string) => void;
  setAgentText: (agent: string, text: string) => void;
  resumeDebate: () => void;
  setContradictions: (items: Contradiction[], requiresDebate: boolean, moderatorError?: string) => void;
  setRound2: (responses: Round2Response[], agents: string[], status: string, errors?: string[]) => void;
  setSynthesis: (data: Synthesis) => void;
  sendInterrupt: (target: string, message: string) => void;
  setError: (msg: string) => void;
  clearError: () => void;
  reset: () => void;
}
