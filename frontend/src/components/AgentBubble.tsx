import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useDebateSocket } from "../hooks/useDebateSocket";
import type { AgentState } from "../types";

interface AgentBubbleProps {
  agent: "bull" | "bear" | "technical" | "macro";
  data: AgentState;
  isInterruptible: boolean;
}

const AGENT_CONFIG = {
  bull: { name: "Yükseliş masası", role: "Bull", mark: "Y", tone: "var(--bm-gain)" },
  bear: { name: "Düşüş masası", role: "Bear", mark: "D", tone: "var(--bm-loss)" },
  technical: { name: "Teknik masa", role: "Technical", mark: "T", tone: "var(--bm-accent)" },
  macro: { name: "Makro masa", role: "Macro", mark: "M", tone: "var(--bm-warn)" },
};

const STANCE_LABELS: Record<string, string> = {
  bullish: "Yükseliş",
  bearish: "Düşüş",
  neutral: "Nötr",
  mixed: "Karışık",
};

export const AgentBubble: React.FC<AgentBubbleProps> = ({ agent, data, isInterruptible }) => {
  const config = AGENT_CONFIG[agent];
  const { sendInterrupt } = useDebateSocket();
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [interruptMessage, setInterruptMessage] = useState("");

  const arg = data.finalArgument;
  const stance = arg?.stance ? STANCE_LABELS[arg.stance] || arg.stance : null;

  const handleInterruptSubmit = () => {
    if (interruptMessage.trim() !== "") {
      sendInterrupt(agent, interruptMessage);
      setIsModalOpen(false);
      setInterruptMessage("");
    }
  };

  return (
    <>
      <motion.article
        className="bm-card flex h-full flex-col overflow-hidden"
        animate={data.isStreaming ? { boxShadow: "0 0 0 1px var(--bm-accent)" } : {}}
        transition={{ duration: 0.2 }}
      >
        <header className="flex items-start justify-between gap-3 px-4 py-3 border-b" style={{ borderColor: "var(--bm-border)" }}>
          <div className="flex items-center gap-3 min-w-0">
            <span
              className="grid h-9 w-9 shrink-0 place-items-center rounded-[6px] border text-[14px] font-semibold"
              style={{ borderColor: config.tone, color: config.tone, fontFamily: "var(--bm-font-serif)" }}
              aria-hidden="true"
            >
              {config.mark}
            </span>
            <div className="min-w-0">
              <h3 className="text-[14px] font-semibold leading-tight truncate" style={{ fontFamily: "var(--bm-font-serif)" }}>
                {config.name}
              </h3>
              <div className="flex items-center gap-2 mt-0.5">
                <span className="bm-mono text-[11px]" style={{ color: "var(--bm-text-faint)" }}>{config.role}</span>
                {stance && <span className="bm-badge !h-[20px] !text-[10.5px]">{stance}</span>}
                {arg?.time_horizon && (
                  <span className="text-[10.5px]" style={{ color: "var(--bm-text-faint)" }}>{arg.time_horizon}</span>
                )}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <span className={`bm-badge !h-[20px] !text-[10.5px] ${data.error ? "is-loss" : ""}`}>
              {data.error ? "başarısız"
                : data.isFinalizing ? "kanıtlar hazırlanıyor"
                : data.isStreaming ? "yazıyor"
                : data.finalArgument ? "tamam" : "bekliyor"}
            </span>
            {isInterruptible && data.isStreaming && (
              <button onClick={() => setIsModalOpen(true)} className="bm-btn bm-btn-quiet !h-7 !px-2 text-[11.5px]">
                İtiraz
              </button>
            )}
          </div>
        </header>

        <div className="flex-1 px-4 py-4 text-[13.5px] leading-6" style={{ color: "var(--bm-text-muted)" }}>
          {data.error ? (
            <span style={{ color: "var(--bm-loss)" }}>
              Bu ajan yanıt üretemedi. Diğer ajanların analizi devam ediyor.
              <span className="block mt-1 text-[12px] break-words">{data.error}</span>
            </span>
          ) : data.currentText ? (
            <MarkdownText text={data.currentText} />
          ) : (
            <span style={{ color: "var(--bm-text-faint)" }}>Bu masa henüz görüş bildirmedi.</span>
          )}
          {data.isStreaming && !data.isFinalizing && !data.error && (
            <span className="inline-block ml-1 animate-pulse" style={{ color: "var(--bm-accent)" }}>▍</span>
          )}
          {data.isFinalizing && !data.error && (
            <p className="mt-2 text-[11.5px]" style={{ color: "var(--bm-text-faint)" }}>
              Görüş tamamlandı; kanıt ve yapılandırılmış özet hazırlanıyor…
            </p>
          )}
        </div>

        <footer className="px-4 pb-4">
          {arg && (arg.evidence?.length ?? 0) > 0 && (
            <div className="mb-2">
              <p className="text-[11px] font-semibold mb-1" style={{ color: "var(--bm-text-faint)" }}>
                Kanıtlar
              </p>
              <ul className="space-y-1">
                {arg.evidence.slice(0, 3).map((ev, i) => (
                  <li key={i} className="text-[12px] leading-5 flex gap-2" style={{ color: "var(--bm-text-muted)" }}>
                    <span style={{ color: "var(--bm-accent)" }}>·</span>
                    <span>{String(ev).slice(0, 180)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </footer>
      </motion.article>

      <AnimatePresence>
        {isModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: "rgba(4, 10, 16, 0.6)" }}>
            <motion.div
              initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.97 }}
              className="bm-card w-full max-w-md p-5"
            >
              <h2 className="bm-title text-[20px] font-semibold mb-1">Bu masaya itiraz</h2>
              <p className="text-[12.5px] mb-4" style={{ color: "var(--bm-text-muted)" }}>
                İtirazınız {config.name} ajanına iletilir ve sonraki turda dikkate alınır.
              </p>
              <div className="space-y-2 mb-3">
                {["Rakamların güncel değil, tekrar kontrol et.", "Sektörel riskleri göz ardı ediyorsun."].map((t) => (
                  <button key={t} onClick={() => setInterruptMessage(t)}
                    className="w-full text-left rounded-[7px] border px-3 py-2 text-[12.5px]"
                    style={{ borderColor: "var(--bm-border)", background: "var(--bm-surface-3)", color: "var(--bm-text-muted)" }}>
                    {t}
                  </button>
                ))}
              </div>
              <textarea
                rows={3}
                className="bm-input !h-auto py-2 resize-none"
                placeholder="Kendi itirazınızı yazın"
                value={interruptMessage}
                onChange={(e) => setInterruptMessage(e.target.value)}
              />
              <div className="mt-4 flex justify-end gap-2">
                <button onClick={() => setIsModalOpen(false)} className="bm-btn bm-btn-quiet">Vazgeç</button>
                <button onClick={handleInterruptSubmit} disabled={!interruptMessage.trim()} className="bm-btn bm-btn-primary">
                  Gönder
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </>
  );
};

/** Minimal, güvenli Markdown: başlık, liste, kalın/italik ve inline kod. */
const renderInline = (text: string): React.ReactNode[] => {
  const nodes: React.ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let last = 0;
  let match: RegExpExecArray | null;
  let key = 0;
  while ((match = re.exec(text)) !== null) {
    if (match.index > last) nodes.push(text.slice(last, match.index));
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(<strong key={`b${key++}`} style={{ color: "var(--bm-text)" }}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code key={`c${key++}`} className="bm-mono px-1 rounded"
          style={{ background: "var(--bm-surface-2)", fontSize: "12px" }}>
          {token.slice(1, -1)}
        </code>
      );
    } else {
      nodes.push(<em key={`i${key++}`}>{token.slice(1, -1)}</em>);
    }
    last = match.index + token.length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
};

const MarkdownText: React.FC<{ text: string }> = ({ text }) => {
  const blocks: React.ReactNode[] = [];
  let list: string[] = [];
  let listType: "ul" | "ol" | null = null;

  const flushList = () => {
    if (!list.length) { listType = null; return; }
    const cls = listType === "ol"
      ? "list-decimal pl-5 mb-2 space-y-0.5"
      : "list-disc pl-5 mb-2 space-y-0.5";
    blocks.push(
      listType === "ol" ? (
        <ol key={`l${blocks.length}`} className={cls}>
          {list.map((item, i) => <li key={i}>{renderInline(item)}</li>)}
        </ol>
      ) : (
        <ul key={`l${blocks.length}`} className={cls}>
          {list.map((item, i) => <li key={i}>{renderInline(item)}</li>)}
        </ul>
      )
    );
    list = [];
    listType = null;
  };

  text.split("\n").forEach((line, idx) => {
    const t = line.trim();
    const heading = t.match(/^(#{1,3})\s+(.*)$/);
    if (heading) {
      flushList();
      const level = heading[1].length;
      const Tag = (level === 1 ? "h3" : level === 2 ? "h4" : "h5") as keyof JSX.IntrinsicElements;
      blocks.push(
        React.createElement(Tag, {
          key: `h${idx}`,
          className: "font-semibold mt-1 mb-1",
          style: { color: "var(--bm-text)", fontSize: level === 1 ? "14.5px" : "13.5px" },
        }, renderInline(heading[2]))
      );
      return;
    }
    const bullet = t.match(/^[-*]\s+(.*)$/);
    if (bullet) {
      if (listType !== "ul") { flushList(); listType = "ul"; }
      list.push(bullet[1]);
      return;
    }
    const numbered = t.match(/^\d+\.\s+(.*)$/);
    if (numbered) {
      if (listType !== "ol") { flushList(); listType = "ol"; }
      list.push(numbered[1]);
      return;
    }
    if (!t) {
      flushList();
      blocks.push(<span key={`s${idx}`} className="block h-1.5" />);
      return;
    }
    flushList();
    blocks.push(<p key={`p${idx}`} className="mb-1.5 last:mb-0">{renderInline(t)}</p>);
  });
  flushList();
  return <>{blocks}</>;
};
