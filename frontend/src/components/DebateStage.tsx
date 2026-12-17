import React, { Suspense, lazy } from "react";
import { useDebateStore } from "../store/debateStore";
import { AgentBubble } from "./AgentBubble";

const SynthesisReport = lazy(() =>
  import("./SynthesisReport").then((m) => ({ default: m.SynthesisReport }))
);

const PHASES = [
  { key: "data_preparing", label: "Veri" },
  { key: "round1", label: "İlk tur" },
  { key: "moderator", label: "Moderatör" },
  { key: "round2", label: "İkinci tur" },
  { key: "synthesis", label: "Rapor" },
];

const PHASE_NOTE: Record<string, string> = {
  data_preparing: "Ortak veri snapshot'ı hazırlanıyor.",
  round1: "Dört ajan bağımsız olarak ilk görüşlerini yazıyor.",
  moderator: "İddialar kanıt ve zaman ufku düzeyinde karşılaştırılıyor.",
  round2: "Yalnızca çelişkiye dahil ajanlar karşı yanıt veriyor.",
  synthesis: "Nihai araştırma raporu derleniyor.",
};

export const DebateStage: React.FC = () => {
  const {
    status, agents, synthesis, error, clearError,
    phase, round2, round2Agents, round2Status, contradictions, moderator, ticker, userInterrupts,
  } = useDebateStore();

  const activeIndex = Math.max(0, PHASES.findIndex((p) => p.key === phase));
  const round2Skipped = round2Status === "skipped" ||
    (phase === "synthesis" && round2Agents.length === 0 && !contradictions.some((c) => c.requires_debate));

  const stepState = (i: number) => {
    if (status === "complete") return "done";
    if (i < activeIndex) return "done";
    if (i > activeIndex) return "todo";
    return "active";
  };

  return (
    <div className="bm-shell py-8">
      {error && status === "idle" && (
        <div className="bm-alert is-error mb-6 flex items-start gap-3" role="alert">
          <span>⚠️</span>
          <div className="flex-1">{error}</div>
          <button onClick={clearError} className="bm-btn bm-btn-quiet !h-7 !px-2" aria-label="Kapat">✕</button>
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <p className="bm-label mb-1">Canlı analiz</p>
          <h1 className="bm-title text-[26px] md:text-[32px] font-semibold">
            {ticker || "Hisse"} <span className="bm-mono text-[14px] align-middle" style={{ color: "var(--bm-text-faint)" }}>
              {moderator.roundStatus}
            </span>
          </h1>
        </div>
      </div>

      {userInterrupts.length > 0 && (
        <div className="bm-alert mb-6" role="status">
          <p className="font-semibold mb-1">İtirazınız alındı — moderatör ve sentez raporu değerlendirecek.</p>
          <ul className="space-y-0.5 text-[13px]">
            {userInterrupts.map((i) => (
              <li key={i.timestamp}>
                <span className="bm-mono">{i.target}</span>: {i.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Aşama çubuğu — yalnızca gerçek backend fazından */}
      <ol className="bm-card mb-7 grid grid-cols-5 divide-x overflow-hidden" style={{ borderColor: "var(--bm-border)" }} aria-label="Analiz aşamaları">
        {PHASES.map((p, i) => {
          const state = stepState(i);
          const skipped = p.key === "round2" && round2Skipped;
          return (
            <li key={p.key} className="px-3 py-3" aria-current={state === "active" ? "step" : undefined}>
              <div className="flex items-center gap-2">
                <span
                  className="grid h-5 w-5 place-items-center rounded-full text-[10.5px] font-semibold"
                  style={{
                    background: state === "done" ? "var(--bm-accent)" : state === "active" ? "var(--bm-accent-soft)" : "var(--bm-surface-2)",
                    color: state === "done" ? "var(--bm-on-accent)" : state === "active" ? "var(--bm-accent-strong)" : "var(--bm-text-faint)",
                    border: `1px solid ${state === "active" ? "var(--bm-accent)" : "transparent"}`,
                  }}
                >
                  {state === "done" ? "✓" : i + 1}
                </span>
                <span className="text-[12.5px] font-semibold truncate"
                  style={{ color: state === "todo" ? "var(--bm-text-faint)" : "var(--bm-text)" }}>
                  {p.label}
                  {skipped && <span className="ml-1 text-[10px]" style={{ color: "var(--bm-text-faint)" }}>(gerekmedi)</span>}
                </span>
              </div>
            </li>
          );
        })}
      </ol>

      {phase && PHASE_NOTE[phase] && status !== "complete" && (
        <p className="text-[12.5px] mb-4" style={{ color: "var(--bm-text-muted)" }}>{PHASE_NOTE[phase]}</p>
      )}

      {/* Ajanlar */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-8">
        <AgentBubble agent="bull" data={agents.bull} isInterruptible={status === "debating" || status === "connecting"} />
        <AgentBubble agent="bear" data={agents.bear} isInterruptible={status === "debating" || status === "connecting"} />
        <AgentBubble agent="technical" data={agents.technical} isInterruptible={status === "debating" || status === "connecting"} />
        <AgentBubble agent="macro" data={agents.macro} isInterruptible={status === "debating" || status === "connecting"} />
      </div>

      {/* Moderatör */}
      {contradictions.length > 0 && (
        <section className="bm-card mb-6">
          <div className="flex items-center justify-between px-4 py-3 border-b" style={{ borderColor: "var(--bm-border)" }}>
            <h2 className="text-[13.5px] font-semibold">Moderatör çelişki tespiti</h2>
            <span className="bm-badge">{contradictions.length} kayıt</span>
          </div>
          <ul>
            {contradictions.map((c) => (
              <li key={c.contradiction_id} className="px-4 py-3.5 border-b last:border-b-0" style={{ borderColor: "var(--bm-border)" }}>
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <span className="bm-mono text-[11px]" style={{ color: "var(--bm-text-faint)" }}>{c.contradiction_id}</span>
                  <span className="text-[13px] font-semibold">{c.topic}</span>
                  <span className="bm-badge !h-[20px] !text-[10.5px]">{c.severity || "low"}</span>
                  <span className={`bm-badge !h-[20px] !text-[10.5px] ${c.requires_debate ? "is-accent" : ""}`}>
                    {c.requires_debate ? "ikinci tur" : "tartışma gerekmiyor"}
                  </span>
                  {c.resolution_status && (
                    <span className={`bm-badge !h-[20px] !text-[10.5px] ${c.resolution_status === "position_updated" ? "is-gain" : "is-warn"}`}>
                      {c.resolution_status === "position_updated" ? "pozisyon güncellendi"
                        : c.resolution_status === "maintained" ? "pozisyon korundu" : "tartışılmadı"}
                    </span>
                  )}
                </div>
                <p className="text-[13px]" style={{ color: "var(--bm-text-muted)" }}>
                  <span className="font-semibold" style={{ color: "var(--bm-text)" }}>{c.agent_a}</span>: {c.claim_a}
                  <span className="mx-2" style={{ color: "var(--bm-text-faint)" }}>—</span>
                  <span className="font-semibold" style={{ color: "var(--bm-text)" }}>{c.agent_b}</span>: {c.claim_b}
                </p>
                {c.reason && <p className="text-[12px] mt-1" style={{ color: "var(--bm-text-faint)" }}>{c.reason}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {round2Skipped && contradictions.length > 0 && (
        <p className="text-[12.5px] mb-6" style={{ color: "var(--bm-text-faint)" }}>
          Kaydedilen çelişkiler hedefli tartışma gerektirmediği için ikinci tur yapılmadı.
        </p>
      )}

      {/* İkinci tur */}
      {round2Agents.length > 0 && (
        <section className="mb-8">
          <h2 className="text-[13.5px] font-semibold mb-3">
            Hedefli ikinci tur
            {round2Status === "partial" && <span className="ml-2 bm-badge is-warn">kısmi</span>}
            {round2Status === "failed" && <span className="ml-2 bm-badge is-loss">başarısız</span>}
          </h2>
          <ol className="relative pl-4 border-l" style={{ borderColor: "var(--bm-border-strong)" }}>
            {round2Agents.map((agent) => {
              const r = round2[agent];
              if (!r) return null;
              return (
                <li key={agent} className="mb-4 last:mb-0 relative">
                  <span className="absolute -left-[21px] top-2 h-2.5 w-2.5 rounded-full" style={{ background: "var(--bm-accent)" }} />
                  <div className="bm-card p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                      <span className="text-[13px] font-semibold" style={{ fontFamily: "var(--bm-font-serif)" }}>
                        {agent} <span className="bm-mono text-[11px] font-normal" style={{ color: "var(--bm-text-faint)" }}>
                          → {(r.responding_to || []).join(", ") || "—"}
                        </span>
                      </span>
                      <span className={`bm-badge !h-[20px] !text-[10.5px] ${r.position_changed ? "is-warn" : ""}`}>
                        {r.position_changed ? "pozisyon güncellendi" : "pozisyon korundu"}
                      </span>
                    </div>
                    <p className="text-[13px] leading-6" style={{ color: "var(--bm-text-muted)" }}>
                      {r.revised_position || r.counter_argument || "—"}
                    </p>
                    {r.reasoning && <p className="text-[12px] mt-1.5" style={{ color: "var(--bm-text-faint)" }}>{r.reasoning}</p>}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      )}

      {status === "complete" && synthesis && (
        <div className="max-w-4xl mx-auto mb-3 flex items-center gap-2">
          <span className="bm-badge is-gain">Rapor hazır</span>
          <span className="text-[12px]" style={{ color: "var(--bm-text-muted)" }}>
            Analiz tamamlandı; nihai araştırma raporu aşağıda.
          </span>
        </div>
      )}

      {status === "complete" && synthesis && (
        <div className="max-w-4xl mx-auto">
          <Suspense fallback={<div className="py-12 text-center text-sm" style={{ color: "var(--bm-text-faint)" }}>Rapor yükleniyor…</div>}>
            <SynthesisReport data={synthesis} />
          </Suspense>
        </div>
      )}
    </div>
  );
};
