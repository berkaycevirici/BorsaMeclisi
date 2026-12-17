import React, { useEffect, useState } from "react";
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
  RadarChart, Radar, PolarGrid, PolarAngleAxis,
} from "recharts";
import type { Synthesis, ManipulationResult } from "../types";
import { useDebateStore } from "../store/debateStore";
import { useTheme } from "../theme";

import { API_BASE as API } from "../config";

const formatMoney = (value?: number | null): string => {
  if (value == null || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  if (abs >= 1e9) return `$${(value / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `$${(value / 1e6).toFixed(1)}M`;
  return `$${value.toFixed(0)}`;
};

const CONFIDENCE_LABELS: Record<string, string> = {
  evidence_strength: "Kanıt gücü",
  data_quality: "Veri kalitesi",
  agreement: "Fikir birliği",
  contradiction_resolution: "Çelişki çözümü",
};

const VERDICT_LABEL: Record<string, string> = {
  BUY: "Alış",
  SELL: "Satış",
  HOLD: "Bekleme",
  WAIT: "Katalizör bekle",
};

const AGENT_NAMES: Record<string, string> = {
  bull: "Yükseliş masası",
  bear: "Düşüş masası",
  technical: "Teknik masa",
  macro: "Makro masa",
};

const InfoDot: React.FC<{ text: string }> = ({ text }) => (
  <span
    title={text}
    aria-label={text}
    className="inline-flex h-4 w-4 items-center justify-center rounded-full border text-[9px] font-bold align-middle ml-1 cursor-help select-none"
    style={{ borderColor: "var(--bm-border-strong)", color: "var(--bm-text-faint)" }}
  >
    i
  </span>
);

const Section: React.FC<{ title: string; aside?: React.ReactNode; children: React.ReactNode }> = ({ title, aside, children }) => (
  <section className="mb-7">
    <div className="flex items-center justify-between gap-3 mb-3">
      <h3 className="text-[13.5px] font-semibold">{title}</h3>
      {aside}
    </div>
    {children}
  </section>
);

interface Props { data: Synthesis; }

export const SynthesisReport: React.FC<Props> = ({ data }) => {
  const { ticker, agents } = useDebateStore();
  const { resolved } = useTheme();
  const [manipulation, setManipulation] = useState<ManipulationResult | null>(null);
  const [priceData, setPriceData] = useState<{ date: string; price: number }[]>([]);

  const sessionId = useDebateStore((s) => s.sessionId);
  const [tgLinked, setTgLinked] = useState<boolean | null>(null);
  const [tgSending, setTgSending] = useState(false);
  const [tgSent, setTgSent] = useState(false);
  const [tgError, setTgError] = useState("");
  const [tgCode, setTgCode] = useState("");
  const [tgInstructions, setTgInstructions] = useState("");

  const axisColor = resolved === "dark" ? "#9fb0ba" : "#53646e";
  const gridColor = resolved === "dark" ? "#22313d" : "#d9e1e4";
  const accentColor = resolved === "dark" ? "#58c6be" : "#0e6f6a";
  const goodColor = resolved === "dark" ? "#4fca98" : "#0f7a54";
  const warnColor = resolved === "dark" ? "#d8ab55" : "#8f6413";
  const badColor = resolved === "dark" ? "#ef8189" : "#b23a48";

  useEffect(() => {
    if (!ticker) return;
    fetch(`${API}/api/manipulation/${ticker}`).then(r => r.json()).then(setManipulation).catch(() => null);
    fetch(`${API}/api/price-history/${ticker}?days=90`).then(r => r.json()).then(d => {
      if (Array.isArray(d)) setPriceData(d);
    }).catch(() => null);
  }, [ticker]);

  useEffect(() => {
    fetch(`${API}/api/telegram/link`, { credentials: "include" })
      .then(r => r.json()).then(d => setTgLinked(!!d.linked))
      .catch(() => setTgLinked(false));
  }, []);

  const refreshLink = async () => {
    try {
      const res = await fetch(`${API}/api/telegram/link`, { credentials: "include" });
      const d = await res.json().catch(() => ({}));
      setTgLinked(!!d.linked);
    } catch { setTgLinked(false); }
  };

  const requestLinkCode = async () => {
    setTgError("");
    try {
      const res = await fetch(`${API}/api/telegram/link/code`, { method: "POST", credentials: "include" });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) { setTgError(d?.detail || "Bağlantı kodu alınamadı."); return; }
      setTgCode(d.code || "");
      setTgInstructions(d.instructions || "");
    } catch { setTgError("Bağlantı kodu alınamadı."); }
  };

  const unlinkTelegram = async () => {
    setTgError("");
    try {
      await fetch(`${API}/api/telegram/link`, { method: "DELETE", credentials: "include" });
      setTgLinked(false); setTgSent(false); setTgCode("");
    } catch { setTgError("Telegram bağlantısı kaldırılamadı."); }
  };

  const sendReport = async () => {
    if (tgSending) return;
    if (!sessionId) { setTgError("Analiz oturumu bulunamadı; raporu yeniden oluşturun."); return; }
    setTgSending(true); setTgError("");
    try {
      const res = await fetch(`${API}/api/telegram/report`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok || d?.ok === false) {
        setTgError(d?.error || d?.detail || "Telegram gönderimi başarısız.");
        return;
      }
      setTgSent(true);
    } catch { setTgError("Telegram'a bağlanılamadı."); }
    finally { setTgSending(false); }
  };

  const radarData = [
    { agent: "Yükseliş", confidence: Math.round((agents.bull.confidence || 0) * 100) },
    { agent: "Düşüş", confidence: Math.round((agents.bear.confidence || 0) * 100) },
    { agent: "Teknik", confidence: Math.round((agents.technical.confidence || 0) * 100) },
    { agent: "Makro", confidence: Math.round((agents.macro.confidence || 0) * 100) },
  ];

  const score = data.confidence_score ?? 0;
  const confidenceColor = score >= 60 ? goodColor : score >= 40 ? warnColor : badColor;
  const verdict = data.verdict || "WAIT";
  const views = [
    { label: "Yükseliş senaryosu", text: data.bull_case, tone: goodColor },
    { label: "Düşüş senaryosu", text: data.bear_case, tone: badColor },
    { label: "Teknik görünüm", text: data.technical_view, tone: "var(--bm-accent)" },
    { label: "Makro görünüm", text: data.macro_view, tone: warnColor },
  ].filter(v => v.text);

  return (
    <article className="bm-card p-5 md:p-8">
      {/* Karar + güven */}
      <header className="grid gap-6 md:grid-cols-[1.4fr_0.6fr] items-start pb-6 border-b" style={{ borderColor: "var(--bm-border)" }}>
        <div>
          <p className="bm-label mb-1">Nihai değerlendirme</p>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="bm-title text-[30px] md:text-[36px] font-semibold">{VERDICT_LABEL[verdict] || verdict}</h2>
            <span className="bm-badge" style={{ color: confidenceColor, borderColor: confidenceColor }}>
              {verdict}
            </span>
          </div>
          <p className="mt-3 text-[14px] leading-6 max-w-[65ch]" style={{ color: "var(--bm-text-muted)" }}>
            {data.summary_one_line}
          </p>
        </div>
        <div>
          <div className="flex items-baseline justify-between mb-2">
            <span className="text-[12.5px] font-semibold">Güven skoru<InfoDot text="Kalibre edilmiş istatistiksel olasılık değildir. Kanıt gücü, veri kalitesi, fikir birliği ve çözülen çelişkilere göre 0-100 hesaplanır." /></span>
            <span className="bm-mono text-[22px] font-semibold" style={{ color: confidenceColor }}>{score.toFixed(1)}</span>
          </div>
          <div className="bm-meter"><span style={{ width: `${Math.max(0, Math.min(100, score))}%`, background: confidenceColor }} /></div>
          <p className="mt-2 text-[11.5px] leading-5" style={{ color: "var(--bm-text-faint)" }}>
            {data.confidence_note || "0-100 güven skoru; istatistiksel olasılık değildir."}
          </p>
          {data.confidence_breakdown?.components && (
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-[11.5px]">
              {Object.entries(data.confidence_breakdown.components).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2">
                  <dt style={{ color: "var(--bm-text-faint)" }}>
                    {CONFIDENCE_LABELS[k] || k.split("_").join(" ")}
                  </dt>
                  <dd className="bm-mono" style={{ color: "var(--bm-text-muted)" }}>{v}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </header>

      {(data.failed_agents || []).length > 0 && (
        <div className="bm-alert is-warn my-6">
          <p className="font-semibold mb-1" style={{ color: "var(--bm-text)" }}>
            Bazı ajanlar yanıt üretemedi
          </p>
          <p>
            {(data.failed_agents || []).map((a) => AGENT_NAMES[a] || a).join(", ")}.
            Rapor yalnızca gerçekten üretilmiş ajan sonuçlarını içerir; eksik ajanlar için
            görüş uydurulmadı.
          </p>
        </div>
      )}

      {/* Grafikler */}
      <div className="grid gap-4 md:grid-cols-2 my-7">
        {priceData.length > 0 && (
          <div className="bm-panel p-4">
            <p className="text-[12.5px] font-semibold mb-3">90 günlük fiyat</p>
            <ResponsiveContainer width="100%" height={150}>
              <AreaChart data={priceData}>
                <defs>
                  <linearGradient id="bmPrice" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={confidenceColor} stopOpacity={0.22} />
                    <stop offset="100%" stopColor={confidenceColor} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: axisColor }} tickLine={false} axisLine={{ stroke: gridColor }} interval="preserveStartEnd" />
                <YAxis domain={["auto", "auto"]} tick={{ fontSize: 10, fill: axisColor }} tickLine={false} axisLine={false} width={52} />
                <Tooltip
                  formatter={(v: unknown) => [Number(v).toFixed(2), "Fiyat"]}
                  contentStyle={{ background: "var(--bm-surface)", border: "1px solid var(--bm-border)", borderRadius: 8, fontSize: 12, color: "var(--bm-text)" }}
                  labelStyle={{ color: "var(--bm-text-muted)" }}
                />
                <Area type="monotone" dataKey="price" stroke={confidenceColor} strokeWidth={1.8} fill="url(#bmPrice)" dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
        <div className="bm-panel p-4">
          <p className="text-[12.5px] font-semibold mb-3">Ajan güven seviyeleri</p>
          <ResponsiveContainer width="100%" height={150}>
            <RadarChart data={radarData}>
              <PolarGrid stroke={gridColor} />
              <PolarAngleAxis dataKey="agent" tick={{ fontSize: 11, fill: axisColor }} />
              <Radar name="Güven" dataKey="confidence" stroke={accentColor} fill={accentColor} fillOpacity={0.18} />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Ajan görüşleri */}
      {views.length > 0 && (
        <Section title="İlk tur ajan görüşleri">
          <div className="grid gap-4 md:grid-cols-2">
            {views.map((v) => (
              <div key={v.label} className="bm-card-flat p-4" style={{ borderLeft: `3px solid ${v.tone}` }}>
                <p className="text-[12px] font-semibold mb-1.5" style={{ color: "var(--bm-text-muted)" }}>{v.label}</p>
                <p className="text-[13px] leading-6">{v.text}</p>
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Çelişkiler */}
      {(data.contradictions || []).length > 0 && (
        <Section title="Çelişkiler" aside={<span className="bm-badge">{data.contradictions!.length}</span>}>
          <div className="bm-card-flat overflow-x-auto">
            <table className="bm-table min-w-[620px]">
              <thead>
                <tr><th>Konu</th><th>Taraflar</th><th>Durum</th></tr>
              </thead>
              <tbody>
                {(data.contradictions || []).map((c) => (
                  <tr key={c.contradiction_id}>
                    <td>
                      <span className="bm-mono text-[11px] mr-2" style={{ color: "var(--bm-text-faint)" }}>{c.contradiction_id}</span>
                      <span className="font-semibold" style={{ color: "var(--bm-text)" }}>{c.topic}</span>
                      {c.reason && <p className="text-[12px] mt-1" style={{ color: "var(--bm-text-faint)" }}>{c.reason}</p>}
                    </td>
                    <td className="text-[12.5px]">
                      {c.agent_a}: {c.claim_a}<br />
                      {c.agent_b}: {c.claim_b}
                    </td>
                    <td>
                      <span className={`bm-badge ${c.resolution_status === "position_updated" ? "is-gain" : "is-warn"}`}>
                        {c.resolution_status === "position_updated" ? "güncellendi"
                          : c.resolution_status === "maintained" ? "korundu" : "tartışılmadı"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {data.synthesis_fallback && (
        <div className="bm-alert mb-7">
          Sentez modeli yanıt vermedi; bu rapor ajan çıktılarından otomatik derlendi.
        </div>
      )}

      {(data.user_interrupts || []).length > 0 && (
        <Section title="Kullanıcı itirazları">
          <ul className="space-y-1.5 mb-3 text-[13.5px]">
            {(data.user_interrupts || []).map((i, idx) => (
              <li key={idx}><span className="bm-mono">{i.target}</span>: {i.message}</li>
            ))}
          </ul>
          {data.user_objections_response && (
            <p className="text-[14px] leading-relaxed">{data.user_objections_response}</p>
          )}
        </Section>
      )}

      {/* İkinci tur */}
      {data.round2_performed === false && data.round2_note && (
        <div className="bm-alert mb-7">{data.round2_note}</div>
      )}
      {(data.second_round_responses || []).length > 0 && (
        <Section title="İkinci tur yanıtları">
          <ul className="space-y-3">
            {(data.second_round_responses || []).map((r) => (
              <li key={r.agent} className="bm-card-flat p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                  <span className="text-[13px] font-semibold" style={{ fontFamily: "var(--bm-font-serif)" }}>
                    {AGENT_NAMES[r.agent] || r.agent}
                    <span className="bm-mono text-[11px] font-normal ml-2" style={{ color: "var(--bm-text-faint)" }}>
                      → {(r.responding_to || []).join(", ") || "—"}
                    </span>
                  </span>
                  <span className={`bm-badge ${r.position_changed ? "is-warn" : ""}`}>
                    {r.position_changed ? "pozisyon güncellendi" : "pozisyon korundu"}
                  </span>
                </div>
                <p className="text-[13px] leading-6" style={{ color: "var(--bm-text-muted)" }}>
                  {r.revised_position || r.counter_argument}
                </p>
                {r.reasoning && <p className="text-[12px] mt-1" style={{ color: "var(--bm-text-faint)" }}>{r.reasoning}</p>}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {/* Uzlaşı / ayrışma / riskler */}
      <div className="grid gap-4 md:grid-cols-2 mb-7">
        <div className="bm-card-flat p-4" style={{ borderLeft: "3px solid var(--bm-gain)" }}>
          <p className="text-[12.5px] font-semibold mb-2">Uzlaşılan noktalar</p>
          <ul className="space-y-1.5">
            {(data.convergence_points || []).map((p, i) => (
              <li key={i} className="text-[12.5px] leading-5 flex gap-2" style={{ color: "var(--bm-text-muted)" }}>
                <span style={{ color: "var(--bm-gain)" }}>·</span>{p}
              </li>
            ))}
            {(data.convergence_points || []).length === 0 && <li className="text-[12.5px]" style={{ color: "var(--bm-text-faint)" }}>Kayıt yok.</li>}
          </ul>
        </div>
        <div className="bm-card-flat p-4" style={{ borderLeft: "3px solid var(--bm-loss)" }}>
          <p className="text-[12.5px] font-semibold mb-2">Uzlaşılamayan / çözülmemiş</p>
          <ul className="space-y-1.5">
            {(data.divergence_points || []).map((p, i) => (
              <li key={i} className="text-[12.5px] leading-5 flex gap-2" style={{ color: "var(--bm-text-muted)" }}>
                <span style={{ color: "var(--bm-loss)" }}>·</span>{p}
              </li>
            ))}
            {(data.unresolved_contradictions || []).map((c) => (
              <li key={c.contradiction_id} className="text-[12.5px] leading-5 flex gap-2" style={{ color: "var(--bm-text-muted)" }}>
                <span style={{ color: "var(--bm-loss)" }}>·</span>{c.topic}
              </li>
            ))}
            {(data.divergence_points || []).length === 0 && (data.unresolved_contradictions || []).length === 0 && (
              <li className="text-[12.5px]" style={{ color: "var(--bm-text-faint)" }}>Kayıt yok.</li>
            )}
          </ul>
        </div>
      </div>

      <Section title="Riskler ve izlenecekler">
        <div className="grid gap-4 md:grid-cols-2">
          <ul className="space-y-1.5">
            {(data.key_risk_factors || []).map((r, i) => {
              const point = typeof r === "string" ? r : (r as { point?: string }).point || "";
              const agent = typeof r === "string" ? "" : (r as { agent?: string }).agent || "";
              return (
                <li key={i} className="text-[12.5px] leading-5" style={{ color: "var(--bm-text-muted)" }}>
                  {agent && <span className="bm-mono text-[11px] mr-2" style={{ color: "var(--bm-text-faint)" }}>{agent}</span>}
                  {point}
                </li>
              );
            })}
          </ul>
          <ul className="space-y-1.5">
            {(data.what_to_watch || []).map((w, i) => (
              <li key={i} className="text-[12.5px] leading-5 flex gap-2" style={{ color: "var(--bm-text-muted)" }}>
                <span style={{ color: "var(--bm-accent)" }}>·</span>{w}
              </li>
            ))}
          </ul>
        </div>
      </Section>

      {manipulation && manipulation.risk_score >= 30 && (
        <div className="bm-alert is-warn mb-7">
          <p className="font-semibold mb-1" style={{ color: "var(--bm-text)" }}>
            Olası manipülasyon sinyali · {manipulation.risk_level} ({manipulation.risk_score}/100)
          </p>
          <ul className="space-y-1">
            {(manipulation.flags || []).map((f, i) => <li key={i}>· {f}</li>)}
          </ul>
        </div>
      )}

      {/* Finansal özet — SEC 10-K */}
      {data.financial_metrics && data.financial_metrics.free_cash_flow != null && (
        <Section title="Finansal özet" aside={
          <span className="text-[11.5px]" style={{ color: "var(--bm-text-faint)" }}>
            {data.financial_metrics.source || "SEC EDGAR XBRL"}
            {data.financial_metrics.as_of ? ` · ${data.financial_metrics.as_of}` : ""}
          </span>
        }>
          <div className="bm-panel p-4 grid gap-4 sm:grid-cols-3">
            <div>
              <p className="bm-label mb-1">Serbest nakit akışı</p>
              <p className="bm-mono text-[20px] font-semibold" style={{ color: "var(--bm-gain)" }}>
                {formatMoney(data.financial_metrics.free_cash_flow)}
              </p>
            </div>
            <div>
              <p className="bm-label mb-1">İşletme nakit akışı</p>
              <p className="bm-mono text-[15px] font-semibold">
                {formatMoney(data.financial_metrics.operating_cash_flow)}
              </p>
            </div>
            <div>
              <p className="bm-label mb-1">Capex</p>
              <p className="bm-mono text-[15px] font-semibold">
                {formatMoney(data.financial_metrics.capex)}
              </p>
            </div>
          </div>
          <p className="mt-2 text-[11.5px]" style={{ color: "var(--bm-text-faint)" }}>
            {data.financial_metrics.method || "10-K işletme nakit akışı − capex"}
            {data.financial_metrics.filed_at ? ` · bildirilme: ${data.financial_metrics.filed_at}` : ""}
            {data.financial_metrics.currency ? ` · ${data.financial_metrics.currency}` : ""}
          </p>
        </Section>
      )}

      {/* Veri kalitesi */}
      {data.data_quality && (
        <Section title="Veri kalitesi" aside={
          <span className="text-[11.5px]" style={{ color: "var(--bm-text-faint)" }}>
            {data.data_quality.price?.as_of ? `fiyat: ${data.data_quality.price.as_of}` : "fiyat tarihi bilinmiyor"}
          </span>
        }>
          <div className="bm-panel p-4 space-y-2 text-[12.5px]" style={{ color: "var(--bm-text-muted)" }}>
            <div className="flex flex-wrap gap-1.5">
              {(data.data_quality.sources || []).map((s, i) => <span key={i} className="bm-badge">{s}</span>)}
            </div>
            {data.data_quality.price && (
              <p>
                Fiyat: {data.data_quality.price.kind === "live" ? "canlı" : data.data_quality.price.kind === "last_close" ? "son kapanış (canlı değil)" : "yok"}
                {data.data_quality.price.currency ? ` · ${data.data_quality.price.currency}` : ""}
                {data.data_quality.price.source ? ` · ${data.data_quality.price.source}` : ""}
              </p>
            )}
            {data.data_quality.fallback_used && <p style={{ color: "var(--bm-warn)" }}>Bazı veriler fallback kaynaklı; güncel olmayabilir.</p>}
            {(data.data_quality.stale_warnings || []).map((w, i) => <p key={i} style={{ color: "var(--bm-warn)" }}>· {w}</p>)}
            {(data.data_quality.missing_fields || []).length > 0 && (
              <p>Eksik veri: {(data.data_quality.missing_fields || []).join(", ")}</p>
            )}
            {(data.filings || []).length > 0 && (
              <div>
                <span className="font-semibold" style={{ color: "var(--bm-text)" }}>SEC bildirimleri: </span>
                {(data.filings || []).slice(0, 5).map((f, i) => (
                  <span key={i} className="mr-3 inline-block">
                    {f.url ? <a className="bm-link" href={f.url} target="_blank" rel="noopener noreferrer">{f.type} · {f.filed_at}</a> : `${f.type} · ${f.filed_at}`}
                  </span>
                ))}
              </div>
            )}
          </div>
        </Section>
      )}

      {/* Telegram */}
      <Section title="Telegram ile rapor al">
        <div className="bm-panel p-4">
          {tgLinked === null && <p className="text-[12.5px]" style={{ color: "var(--bm-text-muted)" }}>Bağlantı durumu kontrol ediliyor…</p>}

          {tgLinked === false && (
            <div className="space-y-2.5">
              <p className="text-[12.5px]" style={{ color: "var(--bm-text-muted)" }}>
                Telegram hesabınız bağlı değil. Bağlantı kodu alıp botumuza gönderin.
              </p>
              <div className="flex flex-wrap gap-2">
                <button onClick={requestLinkCode} className="bm-btn bm-btn-primary !h-9">Bağlantı kodu al</button>
                <button onClick={refreshLink} className="bm-btn !h-9">Durumu yenile</button>
              </div>
              {tgCode && (
                <div className="bm-inset p-3 text-[12.5px]">
                  <p className="font-semibold">Kod: <span className="bm-mono">{tgCode}</span></p>
                  <p style={{ color: "var(--bm-text-muted)" }}>{tgInstructions}</p>
                </div>
              )}
            </div>
          )}

          {tgLinked === true && (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-3">
                <button onClick={sendReport} disabled={tgSending} className="bm-btn bm-btn-primary !h-9">
                  {tgSending ? "Gönderiliyor…" : tgSent ? "Tekrar gönder" : "Telegram'dan rapor al"}
                </button>
                <button onClick={unlinkTelegram} className="bm-btn bm-btn-quiet !h-9 !px-2 text-[12px]">Bağlantıyı kaldır</button>
              </div>
              {tgSent && !tgError && <p className="text-[12px] font-semibold" style={{ color: "var(--bm-gain)" }}>Telegram'a gönderildi.</p>}
              <p className="text-[11.5px]" style={{ color: "var(--bm-text-faint)" }}>
                Yalnızca bu butona bastığınızda, yalnızca bu rapor gönderilir.
              </p>
            </div>
          )}
          {tgError && <p className="text-[12px] font-semibold mt-2" style={{ color: "var(--bm-loss)" }}>{tgError}</p>}
        </div>
      </Section>

      <div className="border-t pt-4 text-[11.5px] text-center" style={{ borderColor: "var(--bm-border)", color: "var(--bm-text-faint)" }}>
        {data.disclaimer || "Bu eğitim amaçlıdır, yatırım tavsiyesi değildir."}
      </div>
    </article>
  );
};
