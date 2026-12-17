import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence } from "framer-motion";
import { usePortfolioStore } from "../store/portfolioStore";
import { useDebateSocket } from "../hooks/useDebateSocket";
import { useDebateStore } from "../store/debateStore";

import { API_BASE as API } from "../config";
const QUICK = ["NVDA", "AAPL", "MSFT", "TSLA", "AMZN"];

interface QuickResult {
  verdict?: string;
  score?: number;
  signals?: string[];
}

interface Quote {
  c?: number | null;
  dp?: number;
  last_close?: number | null;
  is_fallback?: boolean;
  source?: string | null;
  as_of?: string | null;
}

export const Portfolio: React.FC = () => {
  const [open, setOpen]         = useState(false);
  const [ticker, setTicker]     = useState("");
  const [qty, setQty]           = useState("");
  const [price, setPrice]       = useState("");
  const [currency, setCurrency] = useState<"USD" | "TRY">("USD");
  const [quotes, setQuotes]     = useState<Record<string, Quote>>({});
  const [quickRes, setQuickRes] = useState<Record<string, QuickResult>>({});

  const { items, loading, fetch, add, remove } = usePortfolioStore();
  const { sendDebateStart } = useDebateSocket();
  const { status } = useDebateStore();

  // Fetch list when panel opens
  useEffect(() => { if (open) fetch(); }, [open, fetch]);

  // Refresh live quotes every 15 s
  useEffect(() => {
    if (!open || items.length === 0) return;
    const refresh = async () => {
      const results: Record<string, Quote> = {};
      await Promise.all(items.map(async (it) => {
        try {
          const r = await globalThis.fetch(`${API}/api/quote/${it.ticker}`);
          results[it.ticker] = await r.json();
        } catch { /**/ }
      }));
      setQuotes(results);
    };
    refresh();
    const id = setInterval(refresh, 15000);
    return () => clearInterval(id);
  }, [open, items]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    const t = ticker.trim().toUpperCase();
    if (!t) return;
    await add(t, parseFloat(qty) || 0, parseFloat(price) || 0, currency);
    setTicker(""); setQty(""); setPrice("");
  };

  const handleQuick = async (t: string) => {
    try {
      const r = await globalThis.fetch(`${API}/api/quick/${t}`);
      const d = await r.json();
      setQuickRes(prev => ({ ...prev, [t]: d }));
    } catch { /**/ }
  };

  const totalValue = items.reduce((sum, it) => {
    const q = quotes[it.ticker];
    const cur = q?.c ?? q?.last_close ?? 0;
    const val = (it.quantity || 0) * cur;
    return sum + val;
  }, 0);

  const verdictColor = (v?: string) =>
    v === "AL" ? "text-[var(--bm-gain)] bg-[var(--bm-gain-soft)] border-[var(--bm-gain)]" :
    v === "SAT" ? "text-[var(--bm-loss)] bg-[var(--bm-loss-soft)] border-[var(--bm-loss)]" :
    "text-[var(--bm-warn)] bg-[var(--bm-warn-soft)] border-[var(--bm-warn)]";

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="relative flex items-center gap-1.5 px-3 py-2 bg-[var(--bm-surface)] border border-[var(--bm-border)] rounded-xl text-sm font-bold text-[var(--bm-text-muted)] hover:bg-[var(--bm-surface-3)] shadow-sm transition-all shrink-0"
      >
        <span>💼</span>
        <span className="hidden sm:block">Portföy</span>
        {items.length > 0 && (
          <span className="absolute -top-1.5 -right-1.5 w-4 h-4 bg-[var(--bm-accent)] text-[var(--bm-on-accent)] text-[10px] rounded-full flex items-center justify-center font-black">
            {items.length}
          </span>
        )}
      </button>

      {createPortal(
      <AnimatePresence>
        {open && (
          <>
            <motion.div
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="fixed inset-0 bg-black/40 z-50 backdrop-blur-sm"
              onClick={() => setOpen(false)}
            />
            <motion.div
              initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }}
              transition={{ type: "spring", damping: 30, stiffness: 300 }}
              className="fixed right-0 top-0 h-full w-full max-w-md bg-[var(--bm-surface)] shadow-2xl z-50 flex flex-col overflow-hidden"
            >
              {/* Header */}
              <div className="p-4 border-b border-[var(--bm-border)] flex items-center justify-between bg-[var(--bm-surface-2)]">
                <div>
                  <h2 className="text-lg font-black text-[var(--bm-text)]">💼 Portföyüm</h2>
                  {totalValue > 0 && (
                    <p className="text-xs text-[var(--bm-text-muted)] font-medium">
                      Toplam: <span className="font-black text-[var(--bm-text)]">${totalValue.toLocaleString("tr-TR", { maximumFractionDigits: 0 })}</span>
                    </p>
                  )}
                </div>
                <button onClick={() => setOpen(false)} className="text-[var(--bm-text-faint)] hover:text-[var(--bm-text)] text-xl font-bold w-8 h-8 flex items-center justify-center rounded-lg hover:bg-[var(--bm-surface-3)]">✕</button>
              </div>

              {/* Add form */}
              <div className="p-4 border-b border-[var(--bm-border)]">
                <form onSubmit={handleAdd} className="space-y-2">
                  <div className="flex gap-2">
                    <input
                      value={ticker}
                      onChange={e => setTicker(e.target.value.toUpperCase())}
                      placeholder="AAPL, NVDA..."
                      maxLength={12}
                      className="flex-1 px-3 py-2 border border-[var(--bm-border)] rounded-lg text-sm font-bold uppercase focus:ring-2 focus:ring-[var(--bm-focus)] outline-none"
                      required
                    />
                    <select
                      value={currency}
                      onChange={e => setCurrency(e.target.value as "USD" | "TRY")}
                      className="px-2 py-2 border border-[var(--bm-border)] rounded-lg text-xs font-bold bg-[var(--bm-surface)] focus:ring-2 focus:ring-[var(--bm-focus)] outline-none"
                    >
                      <option value="USD">USD</option>
                      <option value="TRY">TRY</option>
                    </select>
                  </div>
                  <div className="flex gap-2">
                    <input
                      value={qty}
                      onChange={e => setQty(e.target.value)}
                      placeholder="Lot/Adet"
                      type="number" min="0" step="any"
                      className="flex-1 px-3 py-2 border border-[var(--bm-border)] rounded-lg text-sm focus:ring-2 focus:ring-[var(--bm-focus)] outline-none"
                    />
                    <input
                      value={price}
                      onChange={e => setPrice(e.target.value)}
                      placeholder="Ort. Fiyat"
                      type="number" min="0" step="any"
                      className="flex-1 px-3 py-2 border border-[var(--bm-border)] rounded-lg text-sm focus:ring-2 focus:ring-[var(--bm-focus)] outline-none"
                    />
                    <button type="submit" className="px-4 py-2 bg-[var(--bm-accent)] text-[var(--bm-on-accent)] rounded-lg text-sm font-bold hover:bg-[var(--bm-accent-strong)] whitespace-nowrap">
                      + Ekle
                    </button>
                  </div>
                </form>

                {/* Hızlı ekle */}
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {QUICK.map(t => (
                    <button key={t} onClick={() => setTicker(t)}
                      className="px-2 py-1 bg-orange-50 border border-orange-200 text-orange-700 text-xs font-bold rounded-lg hover:bg-orange-100">
                      {t}
                    </button>
                  ))}
                </div>
              </div>

              {/* List */}
              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {loading && <p className="text-sm text-[var(--bm-text-faint)] text-center py-8">Yükleniyor...</p>}
                {!loading && items.length === 0 && (
                  <div className="text-center py-16">
                    <p className="text-4xl mb-3">📭</p>
                    <p className="text-sm text-[var(--bm-text-faint)] font-medium">Portföy boş.<br/>Hisse ekleyerek başlayın.</p>
                  </div>
                )}
                {items.map(item => {
                  const q = quotes[item.ticker];
                  const isFallback = q?.is_fallback === true;
                  const curPrice = q?.c ?? 0;
                  const displayPrice = curPrice > 0 ? curPrice : (q?.last_close ?? 0);
                  const change = q?.dp || 0;
                  const value = (item.quantity || 0) * curPrice;
                  const costBasis = (item.quantity || 0) * (item.avg_price || 0);
                  const pnl = value - costBasis;
                  const pnlPct = costBasis > 0 ? (pnl / costBasis) * 100 : 0;
                  const qr = quickRes[item.ticker];

                  return (
                    <motion.div key={item.ticker} initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }}
                      className="bg-[var(--bm-surface)] border border-[var(--bm-border)] rounded-2xl p-4 shadow-sm space-y-3">

                      {/* Row 1: ticker + price */}
                      <div className="flex items-start justify-between">
                        <div>
                          <p className="font-black text-[var(--bm-text)]">{item.ticker}</p>
                          <p className="text-xs text-[var(--bm-text-faint)]">
                            {item.quantity > 0 ? `${item.quantity} lot` : ""}
                            {item.avg_price > 0 ? ` · Maliyet: ${item.avg_price.toFixed(2)} ${item.currency}` : ""}
                          </p>
                        </div>
                        <div className="text-right">
                          {displayPrice > 0 ? (
                            <>
                              <p className="font-black text-[var(--bm-text)]">{displayPrice.toFixed(2)} <span className="text-xs text-[var(--bm-text-faint)]">{item.currency}</span></p>
                              {isFallback ? (
                                <p className="text-xs font-bold text-amber-600">
                                  kapanış{q?.as_of ? ` · ${q.as_of}` : ""}
                                </p>
                              ) : (
                                <p className={`text-xs font-bold ${change >= 0 ? "text-[var(--bm-gain)]" : "text-[var(--bm-loss)]"}`}>
                                  {change >= 0 ? "▲" : "▼"} {Math.abs(change).toFixed(2)}%
                                </p>
                              )}
                            </>
                          ) : (
                            <p className="text-xs text-[var(--bm-text-faint)]">—</p>
                          )}
                        </div>
                      </div>

                      {/* Row 2: P&L */}
                      {value > 0 && (
                        <div className="flex gap-3 bg-[var(--bm-surface-2)] rounded-xl p-2.5">
                          <div className="flex-1 text-center">
                            <p className="text-xs text-[var(--bm-text-faint)]">Değer</p>
                            <p className="text-sm font-black text-[var(--bm-text)]">${value.toFixed(0)}</p>
                          </div>
                          <div className="flex-1 text-center">
                            <p className="text-xs text-[var(--bm-text-faint)]">K/Z</p>
                            <p className={`text-sm font-black ${pnl >= 0 ? "text-[var(--bm-gain)]" : "text-[var(--bm-loss)]"}`}>
                              {pnl >= 0 ? "+" : ""}{pnl.toFixed(0)} ({pnlPct.toFixed(1)}%)
                            </p>
                          </div>
                        </div>
                      )}

                      {/* Row 3: Quick analysis result */}
                      {qr && (
                        <div className={`flex items-center gap-2 px-3 py-2 rounded-xl border text-xs font-bold ${verdictColor(qr.verdict)}`}>
                          <span className="font-black">{qr.verdict}</span>
                          <span className="text-[var(--bm-text-faint)]">·</span>
                          <span className="font-normal truncate">{qr.signals?.[0] || ""}</span>
                        </div>
                      )}

                      {/* Row 4: actions */}
                      <div className="flex gap-2">
                        <button onClick={() => handleQuick(item.ticker)}
                          className="flex-1 py-1.5 bg-purple-50 border border-purple-200 text-purple-700 text-xs font-bold rounded-lg hover:bg-purple-100">
                          ⚡ Hızlı Analiz
                        </button>
                        <button onClick={() => { setOpen(false); sendDebateStart(item.ticker); }}
                          disabled={status === "debating" || status === "connecting"}
                          className="flex-1 py-1.5 bg-[var(--bm-accent)] text-[var(--bm-on-accent)] text-xs font-bold rounded-lg hover:bg-[var(--bm-accent-strong)] disabled:opacity-40">
                          🤖 Tartışma
                        </button>
                        <button onClick={() => remove(item.ticker)}
                          className="px-3 py-1.5 text-[var(--bm-loss)] hover:text-[var(--bm-loss)] text-xs font-bold hover:bg-[var(--bm-loss-soft)] rounded-lg">
                          ✕
                        </button>
                      </div>
                    </motion.div>
                  );
                })}
              </div>
            </motion.div>
          </>
        )}
      </AnimatePresence>,
      document.body,
      )}
    </>
  );
};
