import { useRef, useCallback } from "react";
import { useDebateStore } from "../store/debateStore";

import { WS_URL } from "../config";
const MAX_RECONNECTS = 3;

// Tekil WebSocket + tek mesaj dağıtıcı. Önceden her bileşen kendi
// listener'ını ekliyordu; aynı token 4-5 kez yazılıyordu. Artık mesajlar
// tek yerden store'a uygulanır.
let _ws: WebSocket | null = null;
let _activePayload: string | null = null;
let _terminal = false;
let _reconnectAttempts = 0;
let _reconnectTimer: ReturnType<typeof setTimeout> | null = null;

function dispatchMessage(raw: string) {
  // Sunucu olaylarının alanları türe göre değişir (bkz. debate_runner.py)
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  let msg: Record<string, any>;
  try {
    msg = JSON.parse(raw);
  } catch {
    return;
  }
  const s = useDebateStore.getState();
  switch (msg.type) {
    case "token_snapshot":
      s.setAgentText(msg.agent, msg.content);
      break;
    case "token":
      s.appendToken(msg.agent, msg.content);
      break;
    case "agent_start":
      s.clearAgent(msg.agent);
      break;
    case "agent_finalizing":
      s.setAgentFinalizing(msg.agent);
      break;
    case "agent_complete":
      s.completeAgent(msg.agent, msg.data);
      break;
    case "agent_error":
      s.setAgentError(msg.agent, msg.message || "Ajan yanıt üretemedi.");
      break;
    case "round_complete":
      s.completeRound(msg.round, msg.contradictions ?? [], msg.next === "round2");
      break;
    case "phase":
      s.setPhase(msg.phase);
      break;
    case "contradictions":
      s.setContradictions(msg.contradictions ?? [], !!msg.requires_debate, msg.moderator_error || undefined);
      break;
    case "round2_complete":
      s.setRound2(msg.responses ?? [], msg.agents ?? [], msg.status ?? "skipped", msg.errors ?? []);
      break;
    case "interrupt_ack":
      if (msg.accepted) s.sendInterrupt(msg.target, msg.message);
      break;
    case "synthesis":
      s.setSynthesis(msg.data);
      break;
    case "error":
      console.error("Backend error:", msg.message);
      _terminal = true;
      _activePayload = null;
      s.setError(msg.message);
      break;
    case "complete":
      _terminal = true;
      _activePayload = null;
      _reconnectAttempts = 0;
      break;
    default:
      break;
  }
}

function sendOnOpen(socket: WebSocket, payload: string) {
  if (socket.readyState === WebSocket.OPEN) {
    socket.send(payload);
  } else {
    socket.addEventListener("open", () => socket.send(payload), { once: true });
  }
}

function scheduleReconnect() {
  if (_terminal || !_activePayload) return;
  const state = useDebateStore.getState();
  if (state.status !== "debating" && state.status !== "connecting") return;
  if (_reconnectAttempts >= MAX_RECONNECTS) {
    state.setError("Sunucu bağlantısı kurulamadı. Analiz durumu korunuyor; sayfayı yenileyip tekrar deneyin.");
    return;
  }
  _reconnectAttempts += 1;
  const delay = 800 * _reconnectAttempts;
  if (_reconnectTimer) clearTimeout(_reconnectTimer);
  _reconnectTimer = setTimeout(() => {
    if (!_activePayload) return;
    // Aynı session_id ile yeniden bağlan: backend birikmiş olayları replay eder.
    useDebateStore.getState().resumeDebate();
    const socket = getOrCreateWS();
    sendOnOpen(socket, _activePayload);
  }, delay);
}

function getOrCreateWS(): WebSocket {
  if (_ws && (_ws.readyState === WebSocket.OPEN || _ws.readyState === WebSocket.CONNECTING)) {
    return _ws;
  }
  _ws = new WebSocket(WS_URL);
  _ws.onmessage = (event) => dispatchMessage(event.data);
  _ws.onerror = (e) => console.error("WS error:", e);
  _ws.onclose = () => {
    _ws = null;
    scheduleReconnect();
  };
  return _ws;
}

export function useDebateSocket() {
  const ws = useRef<WebSocket | null>(null);

  const sendDebateStart = useCallback((ticker: string, question?: string) => {
    const sessionId = `session_${Date.now()}`;
    const store = useDebateStore.getState();
    store.startDebate(ticker);
    store.setSessionId(sessionId);

    const payload = JSON.stringify({
      session_id: sessionId,
      ticker: ticker.toUpperCase(),
      question: question ?? "Bu hisseyi alalım mı?",
    });

    _activePayload = payload;
    _terminal = false;
    _reconnectAttempts = 0;

    const socket = getOrCreateWS();
    ws.current = socket;
    sendOnOpen(socket, payload);
  }, []);

  const sendInterrupt = useCallback((target: string, message: string) => {
    const socket = _ws;
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({
        type: "interrupt",
        payload: { target, message, timestamp: Date.now() },
      }));
    }
  }, []);

  return { sendDebateStart, sendInterrupt };
}
