import React, { useState } from "react";
import { useDebateStore } from "../store/debateStore";
import { Portfolio } from "./Portfolio";
import { useTheme, type ThemeMode } from "../theme";

const NAV = [
  { href: "#genel-bakis", label: "Genel bakış" },
  { href: "#meclis", label: "Ajanlar" },
  { href: "#surec", label: "Süreç" },
  { href: "#veri", label: "Veri kaynakları" },
];

const THEME_LABELS: Record<ThemeMode, string> = {
  light: "Açık",
  dark: "Koyu",
  system: "Sistem",
};

export const DebateHeader: React.FC = () => {
  const { status, moderator, phase, reset } = useDebateStore();
  const { mode, setMode } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const isRunning = status !== "idle" && status !== "complete";

  return (
    <header
      className="sticky top-0 z-40 border-b backdrop-blur"
      style={{ background: "color-mix(in srgb, var(--bm-bg) 86%, transparent)", borderColor: "var(--bm-border)" }}
    >
      <div className="bm-shell flex h-16 items-center gap-4">
        {/* Marka */}
        <a href="#genel-bakis" className="flex items-center gap-2.5 shrink-0" aria-label="BorsaMeclisi ana sayfa">
          <span
            className="grid h-9 w-9 place-items-center rounded-[7px] border text-[13px] font-bold"
            style={{
              borderColor: "var(--bm-accent)",
              color: "var(--bm-accent)",
              fontFamily: "var(--bm-font-serif)",
            }}
          >
            BM
          </span>
          <span className="hidden sm:block leading-tight">
            <span className="bm-title block text-[17px] font-semibold">BorsaMeclisi</span>
            <span className="block text-[11px] font-medium" style={{ color: "var(--bm-text-faint)" }}>
              Yatırım araştırması
            </span>
          </span>
        </a>

        {/* Masaüstü navigasyon — yalnızca ana sayfa bölümleri görünürken */}
        <nav className={`${isRunning || status === "complete" ? "hidden" : "hidden lg:flex"} items-center gap-1 ml-4`} aria-label="Bölümler">
          {NAV.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="rounded-[6px] px-3 py-2 text-[13.5px] font-medium hover:underline decoration-1 underline-offset-4"
              style={{ color: "var(--bm-text-muted)" }}
            >
              {item.label}
            </a>
          ))}
        </nav>

        <div className="flex-1" />

        {/* Çalışma durumu */}
        {isRunning && (
          <div className="hidden md:flex items-center gap-2 mr-1">
            <span className="bm-badge is-accent">
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: "var(--bm-accent)" }} />
              {moderator.roundStatus || "Analiz sürüyor"}
            </span>
            <span className="text-[12px]" style={{ color: "var(--bm-text-faint)" }}>
              {phase === "round2" ? "İkinci tur" : phase === "moderator" ? "Moderatör" : ""}
            </span>
            <button onClick={reset} className="bm-btn bm-btn-quiet !h-8 !px-2 text-[12.5px]">
              İptal
            </button>
          </div>
        )}

        {/* Tema — masaüstü */}
        <div className="bm-seg hidden md:inline-flex" role="group" aria-label="Tema seçimi">
          {(["light", "dark", "system"] as ThemeMode[]).map((m) => (
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>
              {THEME_LABELS[m]}
            </button>
          ))}
        </div>

        {/* Telegram */}
        <a
          href="https://t.me/borsaMeclisi_bot"
          target="_blank"
          rel="noopener noreferrer"
          title="Telegram botu"
          className="bm-btn bm-btn-quiet !h-9 !px-2.5 hidden sm:inline-flex"
        >
          <span className="text-[15px]">✈️</span>
          <span className="text-[13px]">Telegram</span>
        </a>

        <Portfolio />

        {/* Mobil menü */}
        <button
          className="bm-btn bm-btn-quiet !h-9 !px-2 lg:hidden"
          aria-label="Menüyü aç"
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((v) => !v)}
        >
          <span className="text-lg">{mobileOpen ? "✕" : "☰"}</span>
        </button>
      </div>

      {mobileOpen && (
        <div className="lg:hidden border-t" style={{ borderColor: "var(--bm-border)", background: "var(--bm-surface)" }}>
          <div className="bm-shell py-4 space-y-4">
            <nav className="grid gap-1" aria-label="Mobil bölümler">
              {NAV.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className="rounded-[6px] px-3 py-2.5 text-sm font-medium"
                  style={{ color: "var(--bm-text-muted)" }}
                >
                  {item.label}
                </a>
              ))}
              <a href="https://t.me/borsaMeclisi_bot" target="_blank" rel="noopener noreferrer"
                 className="rounded-[6px] px-3 py-2.5 text-sm font-medium" style={{ color: "var(--bm-text-muted)" }}>
                Telegram botu
              </a>
            </nav>
            <div>
              <p className="bm-label mb-2">Tema</p>
              <div className="bm-seg w-full" role="group" aria-label="Tema seçimi">
                {(["light", "dark", "system"] as ThemeMode[]).map((m) => (
                  <button key={m} className="flex-1" aria-pressed={mode === m} onClick={() => setMode(m)}>
                    {THEME_LABELS[m]}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </header>
  );
};
