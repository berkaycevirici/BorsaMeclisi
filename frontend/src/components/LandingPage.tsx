import React, { useState } from "react";
import { motion } from "framer-motion";
import { useDebateSocket } from "../hooks/useDebateSocket";
import { useDebateStore } from "../store/debateStore";

const SEATS = [
  { key: "bull", initial: "Y", name: "Yükseliş masası", role: "Bull", desc: "Büyüme, kârlılık ve olumlu katalizörler." },
  { key: "bear", initial: "D", name: "Düşüş masası", role: "Bear", desc: "Borç, değerleme ve olumsuz senaryolar." },
  { key: "technical", initial: "T", name: "Teknik masa", role: "Technical", desc: "Trend, hacim ve fiyat yapısı." },
  { key: "macro", initial: "M", name: "Makro masa", role: "Macro", desc: "Faiz, enflasyon ve ekonomik rejim." },
];

const STEPS = [
  { n: "1", title: "Veri toplanır", desc: "Ortak bir snapshot oluşturulur; dört ajan aynı veri üzerinde çalışır." },
  { n: "2", title: "Bağımsız görüşler", desc: "Ajanlar birbirinin görüşünü görmeden ilk tur değerlendirmelerini yazar." },
  { n: "3", title: "Çelişki tespiti", desc: "Moderatör iddiaları kanıt ve zaman ufku düzeyinde karşılaştırır." },
  { n: "4", title: "Hedefli ikinci tur", desc: "Yalnızca çelişkiye dahil ajanlar karşı iddiaya yanıt verir." },
  { n: "5", title: "Nihai rapor", desc: "Uzlaşılan, çözülmemiş ve eksik kalan her şey açıkça raporlanır." },
];

const SOURCES = [
  { name: "Finnhub", scope: "NASDAQ fiyat, profil, metrik", state: "Ücretsiz katman kısıtlı", tone: "warn" },
  { name: "SEC EDGAR", scope: "ABD bildirimleri (10-K, 10-Q, 8-K)", state: "Aktif · anahtarsız", tone: "gain" },
  { name: "FRED", scope: "ABD makro göstergeleri", state: "Anahtar gerekir", tone: "warn" },
  { name: "NewsAPI / Finnhub News", scope: "Haber akışı", state: "Plana bağlı", tone: "warn" },
  { name: "yfinance", scope: "BIST fiyat ve geçmiş", state: "Resmî olmayan kaynak", tone: "warn" },
  { name: "KAP", scope: "BIST bildirimleri", state: "Henüz aktif değil", tone: "loss" },
  { name: "TCMB EVDS", scope: "Türkiye makro verisi", state: "Anahtar gerekir", tone: "warn" },
];

export const LandingPage: React.FC = () => {
  const { sendDebateStart } = useDebateSocket();
  const error = useDebateStore((s) => s.error);
  const clearError = useDebateStore((s) => s.clearError);
  const [ticker, setTicker] = useState("NVDA");
  const [market, setMarket] = useState<"NASDAQ" | "BIST">("NASDAQ");

  const start = (e: React.FormEvent) => {
    e.preventDefault();
    const symbol = ticker.trim().toUpperCase();
    if (!symbol) return;
    const payload = market === "BIST"
      ? `BIST:${symbol.replace(/^BIST:/, "")}`
      : symbol.replace(/^NASDAQ:/, "");
    sendDebateStart(payload, "Bu hisseyi alalım mı?");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="bm-shell pb-20">
      {error && (
        <div className="bm-alert is-error mt-4 flex items-start gap-3" role="alert">
          <span className="text-lg leading-none">⚠️</span>
          <div className="flex-1">
            <p className="font-semibold" style={{ color: "var(--bm-text)" }}>Analiz başlatılamadı</p>
            <p>{error}</p>
          </div>
          <button onClick={clearError} aria-label="Hatayı kapat" className="bm-btn bm-btn-quiet !h-7 !px-2">✕</button>
        </div>
      )}

      {/* HERO */}
      <section id="genel-bakis" className="pt-10 md:pt-16 pb-12">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: "easeOut" }}
          className="grid gap-10 lg:grid-cols-[1.15fr_0.85fr] lg:gap-14 items-start"
        >
          <div>
            <p className="bm-label mb-4">BorsaMeclisi · araştırma masası</p>
            <h1 className="bm-title text-[38px] leading-[1.06] sm:text-[48px] lg:text-[56px] font-semibold max-w-[17ch]">
              Hisse kararını tek bir görüşe değil, dört ajanın tartışmasına bırakın.
            </h1>
            <p className="mt-5 text-[15.5px] leading-7 max-w-[62ch]" style={{ color: "var(--bm-text-muted)" }}>
              NASDAQ ve BIST hisseleri Bull, Bear, Technical ve Macro perspektiflerinden incelenir.
              Ajanlar iddialarını kanıtla savunur; moderatör gerçek çelişkileri ayırır ve yalnızca
              gerektiğinde hedefli bir ikinci tur başlatır.
            </p>

            <form onSubmit={start} className="bm-card mt-7 p-3 max-w-[640px]">
              <div className="flex flex-col sm:flex-row gap-2">
                <div className="bm-seg shrink-0" role="group" aria-label="Piyasa">
                  {(["NASDAQ", "BIST"] as const).map((m) => (
                    <button key={m} aria-pressed={market === m} onClick={() => setMarket(m)} type="button">
                      {m}
                    </button>
                  ))}
                </div>
                <input
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value.toUpperCase())}
                  placeholder={market === "NASDAQ" ? "NVDA, AAPL, MSFT…" : "THYAO, ASELS, EREGL…"}
                  maxLength={14}
                  required
                  aria-label="Hisse sembolü"
                  className="bm-input flex-1 font-semibold"
                />
                <button type="submit" className="bm-btn bm-btn-primary shrink-0">
                  Analizi başlat
                </button>
              </div>
              <p className="mt-2 px-1 text-[12px]" style={{ color: "var(--bm-text-faint)" }}>
                BIST sembolleri .IS uzantısı olmadan da çözümlenir. Analiz 2–3 dakika sürer.
              </p>
            </form>
          </div>

          {/* Meclis masası */}
          <div className="bm-card overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b" style={{ borderColor: "var(--bm-border)" }}>
              <span className="text-[13px] font-semibold">Meclis masası</span>
              <span className="bm-badge is-accent">4 ajan</span>
            </div>
            <ul>
              {SEATS.map((s) => (
                <li
                  key={s.key}
                  className="flex items-start gap-3 px-4 py-3.5 border-b last:border-b-0"
                  style={{ borderColor: "var(--bm-border)" }}
                >
                  <span
                    className="grid h-8 w-8 shrink-0 place-items-center rounded-[6px] border text-[13px] font-semibold"
                    style={{ borderColor: "var(--bm-border-strong)", color: "var(--bm-accent)", fontFamily: "var(--bm-font-serif)" }}
                  >
                    {s.initial}
                  </span>
                  <div className="min-w-0">
                    <div className="flex items-baseline gap-2">
                      <span className="text-[13.5px] font-semibold">{s.name}</span>
                      <span className="bm-mono text-[11px]" style={{ color: "var(--bm-text-faint)" }}>{s.role}</span>
                    </div>
                    <p className="text-[12.5px] leading-5" style={{ color: "var(--bm-text-muted)" }}>{s.desc}</p>
                  </div>
                </li>
              ))}
            </ul>
            <div className="px-4 py-3 text-[11.5px]" style={{ color: "var(--bm-text-faint)", background: "var(--bm-surface-3)" }}>
              Cevaplar yatırım tavsiyesi değildir; kaynak ve tarih bilgisiyle birlikte sunulur.
            </div>
          </div>
        </motion.div>
      </section>

      {/* SÜREÇ */}
      <section id="surec" className="py-12 border-t" style={{ borderColor: "var(--bm-border)" }}>
        <div className="flex items-end justify-between gap-4 mb-8">
          <div>
            <h2 className="bm-title text-[26px] md:text-[30px] font-semibold">Tartışma nasıl yürür</h2>
            <p className="mt-1 text-[13.5px]" style={{ color: "var(--bm-text-muted)" }}>
              Her aşama gerçek bir backend olayıyla ilerler; boş adım gösterilmez.
            </p>
          </div>
        </div>
        <ol className="grid gap-px rounded-[var(--bm-radius)] overflow-hidden border md:grid-cols-5"
            style={{ borderColor: "var(--bm-border)", background: "var(--bm-border)" }}>
          {STEPS.map((s) => (
            <li key={s.n} className="p-4 md:p-5" style={{ background: "var(--bm-surface)" }}>
              <div className="flex items-center gap-2 mb-2">
                <span className="bm-mono text-[12px] font-semibold" style={{ color: "var(--bm-accent)" }}>{s.n}</span>
                <span className="h-px flex-1" style={{ background: "var(--bm-border)" }} />
              </div>
              <h3 className="text-[13.5px] font-semibold mb-1">{s.title}</h3>
              <p className="text-[12.5px] leading-5" style={{ color: "var(--bm-text-muted)" }}>{s.desc}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* AJANLAR */}
      <section id="meclis" className="py-12 border-t" style={{ borderColor: "var(--bm-border)" }}>
        <h2 className="bm-title text-[26px] md:text-[30px] font-semibold mb-2">Dört masa, dört bakış</h2>
        <p className="text-[13.5px] mb-7 max-w-[70ch]" style={{ color: "var(--bm-text-muted)" }}>
          Her ajan yalnızca kendi uzmanlık alanından konuşur. Amaç kötümser-iyimser bir anket değil,
          kanıta dayalı bir karşılaştırma üretmektir.
        </p>
        <div className="grid gap-4 md:grid-cols-2">
          {SEATS.map((s) => (
            <article key={s.key} className="bm-card p-5">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2.5">
                  <span className="text-[15px] font-semibold" style={{ fontFamily: "var(--bm-font-serif)" }}>{s.name}</span>
                  <span className="bm-badge">{s.role}</span>
                </div>
              </div>
              <p className="text-[13.5px] leading-6" style={{ color: "var(--bm-text-muted)" }}>{s.desc}</p>
              <div className="mt-4 pt-3 border-t text-[12px]" style={{ borderColor: "var(--bm-border)", color: "var(--bm-text-faint)" }}>
                {s.key === "bull" && "Gelir büyümesi · marjlar · katalizörler"}
                {s.key === "bear" && "Borç yapısı · değerleme · nakit akışı"}
                {s.key === "technical" && "RSI / MACD · hareketli ortalamalar · hacim"}
                {s.key === "macro" && "Faiz · enflasyon · sektör rotasyonu"}
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* VERİ KAYNAKLARI */}
      <section id="veri" className="py-12 border-t" style={{ borderColor: "var(--bm-border)" }}>
        <h2 className="bm-title text-[26px] md:text-[30px] font-semibold mb-2">Veri nereden geliyor</h2>
        <p className="text-[13.5px] mb-6 max-w-[70ch]" style={{ color: "var(--bm-text-muted)" }}>
          Her analiz raporu kullandığı kaynakları, son güncelleme tarihini ve eksik alanları gösterir.
        </p>
        <div className="bm-card overflow-x-auto">
          <table className="bm-table min-w-[560px]">
            <thead>
              <tr>
                <th>Kaynak</th>
                <th>Kapsam</th>
                <th>Durum</th>
              </tr>
            </thead>
            <tbody>
              {SOURCES.map((s) => (
                <tr key={s.name}>
                  <td className="font-semibold" style={{ color: "var(--bm-text)" }}>{s.name}</td>
                  <td>{s.scope}</td>
                  <td>
                    <span className={`bm-badge ${s.tone === "gain" ? "is-gain" : s.tone === "loss" ? "is-loss" : "is-warn"}`}>
                      {s.state}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bm-alert is-warn mt-6 max-w-[80ch]">
          <p className="font-semibold mb-1" style={{ color: "var(--bm-text)" }}>Risk ve kapsam</p>
          BorsaMeclisi eğitim amaçlı bir araştırma aracıdır; çıktıları yatırım tavsiyesi değildir.
          Fiyatlar gecikmeli veya fallback kaynaklı olabilir. Güven skoru kalibre edilmiş bir olasılık değildir.
          KAP ve TCMB EVDS erişimi yapılandırılmadıysa rapor bunu eksik veri olarak işaretler.
        </div>
      </section>
    </div>
  );
};
