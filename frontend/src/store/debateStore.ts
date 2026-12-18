import { create } from "zustand";
import type { DebateStore, AgentState, Contradiction, Round2Response } from "../types";

const initialAgentState: AgentState = {
  currentText: "",
  tokens: [],
  isStreaming: false,
  isFinalizing: false,
  isPaused: false,
  confidence: 0,
  finalArgument: null,
};

const resetAgents = () => ({
  bull: { ...initialAgentState },
  bear: { ...initialAgentState },
  technical: { ...initialAgentState },
  macro: { ...initialAgentState },
});

export const useDebateStore = create<DebateStore>((set) => ({
  ticker: "",
  status: "idle",
  currentRound: 1,
  maxRounds: 3,
  agents: resetAgents(),
  moderator: { contradictions: [], roundStatus: "" },
  synthesis: null,
  userInterrupts: [],
  error: null,
  phase: "",
  sessionId: "",
  contradictions: [],
  round2: {},
  round2Agents: [],
  round2Status: "",

  // ---- Actions ----

  startDebate: (ticker: string) => {
    set({
      ticker,
      status: "debating",
      currentRound: 1,
      synthesis: null,
      agents: resetAgents(),
      moderator: { contradictions: [], roundStatus: "" },
      userInterrupts: [],
      error: null,
      phase: "data_preparing",
      contradictions: [],
      round2: {},
      round2Agents: [],
      round2Status: "",
    });
  },

  appendToken: (agent: string, token: string) => {
    set((state) => {
      const key = agent as keyof typeof state.agents;
      const prev = state.agents[key];
      return {
        status: "debating",
        agents: {
          ...state.agents,
          [key]: {
            ...prev,
            tokens: [...prev.tokens, token],
            currentText: prev.currentText + token,
            isStreaming: true,
          },
        },
      };
    });
  },

  clearAgent: (agent: string) => {
    set((state) => {
      const key = agent as keyof typeof state.agents;
      const prev = state.agents[key];
      return {
        agents: {
          ...state.agents,
          [key]: {
            ...prev,
            tokens: [],
            currentText: "",
            isStreaming: false,
            isFinalizing: false,
            finalArgument: null,
            confidence: 0,
            error: undefined,
          },
        },
      };
    });
  },

  completeAgent: (agent: string, data) => {
    set((state) => {
      const key = agent as keyof typeof state.agents;
      return {
        agents: {
          ...state.agents,
          [key]: {
            ...state.agents[key],
            isStreaming: false,
            isFinalizing: false,
            finalArgument: data,
            confidence: data.confidence_self ?? 0,
            // Stream edilmiş metni koru; bitişte tam metinle değiştirip "silinip
            // yeniden geliyor" görüntüsü oluşturma.
            currentText: state.agents[key].currentText || data.spoken_text || "",
            error: data.status === "failed" ? (data.error || "Ajan yanıt üretemedi.") : undefined,
          },
        },
      };
    });
  },

  completeRound: (round: number, contradictions: string[], requiresDebate?: boolean) => {
    set({
      currentRound: round,
      moderator: {
        contradictions,
        roundStatus:
          requiresDebate === true
            ? `${contradictions.length} anlamlı çelişki — hedefli ikinci tur`
            : contradictions.length > 0
            ? `${contradictions.length} çelişki kaydedildi — tartışma gerekmiyor, sentez`
            : "Anlamlı çelişki yok — senteze geçiliyor",
      },
    });
  },

  setPhase: (phase: string) => set({ phase }),

  setSessionId: (id: string) => set({ sessionId: id }),

  setAgentText: (agent: string, text: string) => {
    set((state) => {
      const key = agent as keyof typeof state.agents;
      return {
        agents: {
          ...state.agents,
          [key]: { ...state.agents[key], currentText: text, isStreaming: true },
        },
      };
    });
  },

  setAgentError: (agent: string, message: string) => {
    set((state) => {
      const key = agent as keyof typeof state.agents;
      return {
        agents: {
          ...state.agents,
          [key]: { ...state.agents[key], isStreaming: false, isFinalizing: false, error: message },
        },
      };
    });
  },

  setAgentFinalizing: (agent: string) => {
    set((state) => {
      const key = agent as keyof typeof state.agents;
      return {
        agents: {
          ...state.agents,
          [key]: { ...state.agents[key], isFinalizing: true },
        },
      };
    });
  },

  resumeDebate: () => {
    set({
      status: "debating",
      phase: "data_preparing",
      agents: resetAgents(),
      moderator: { contradictions: [], roundStatus: "" },
      contradictions: [],
      round2: {},
      round2Agents: [],
      round2Status: "",
      synthesis: null,
      error: null,
    });
  },

  setContradictions: (items: Contradiction[], requiresDebate: boolean, moderatorError?: string) => {
    set((state) => ({
      contradictions: items,
      moderator: {
        ...state.moderator,
        roundStatus: moderatorError
          ? moderatorError
          : items.length === 0
          ? "Anlamlı çelişki yok — senteze geçiliyor"
          : requiresDebate
          ? `${items.length} anlamlı çelişki — hedefli ikinci tur`
          : `${items.length} çelişki kaydedildi — ikinci tur gerekmiyor`,
      },
    }));
  },

  setRound2: (responses: Round2Response[], agents: string[], status: string, errors: string[] = []) => {
    const map: Record<string, Round2Response> = {};
    responses.forEach((r) => { if (r.agent) map[r.agent] = r; });
    set((state) => ({
      round2: map,
      round2Agents: agents,
      round2Status: status,
      moderator: {
        ...state.moderator,
        roundStatus:
          status === "failed"
            ? `İkinci tur başarısız: ${errors.join("; ")}`
            : `${agents.length} ajan ikinci turda yanıt verdi`,
      },
    }));
  },

  setSynthesis: (data) => {
    set((state) => ({
      status: "complete",
      synthesis: data,
      phase: "synthesis",
      moderator: {
        ...state.moderator,
        roundStatus: "Rapor hazır — analiz tamamlandı",
      },
    }));
  },

  sendInterrupt: (target: string, message: string) => {
    set((state) => ({
      userInterrupts: [
        ...state.userInterrupts,
        { target, message, timestamp: Date.now() },
      ],
    }));
  },

  setError: (msg: string) => {
    console.error("Debate error:", msg);
    set({ status: "idle", error: msg });
  },

  clearError: () => set({ error: null }),

  reset: () => {
    set({
      ticker: "",
      status: "idle",
      currentRound: 1,
      agents: resetAgents(),
      moderator: { contradictions: [], roundStatus: "" },
      synthesis: null,
      userInterrupts: [],
      error: null,
      phase: "",
      sessionId: "",
      contradictions: [],
      round2: {},
      round2Agents: [],
      round2Status: "",
    });
  },
}));
