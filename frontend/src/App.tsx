import { lazy, Suspense, useEffect, type FC } from 'react';
import { DebateHeader } from './components/DebateHeader';
import { DebateStage } from './components/DebateStage';
import { useDebateStore } from './store/debateStore';
import { API_BASE } from './config';

const LandingPage = lazy(() =>
  import('./components/LandingPage').then((m) => ({ default: m.LandingPage }))
);

function App() {
  const status = useDebateStore((s) => s.status);

  // Oturum çerezini erkenden oluştur (Telegram rapor eşleştirmesi için)
  useEffect(() => {
    fetch(`${API_BASE}/api/session`, { credentials: "include" }).catch(() => null);
  }, []);

  return (
    <div className="min-h-screen flex flex-col font-sans" style={{ background: "var(--bm-bg)", color: "var(--bm-text)" }}>
      <DebateHeader />
      <main className="flex-1 relative">
        <Suspense fallback={<div className="py-24 text-center text-sm font-bold text-gray-400">Yükleniyor…</div>}>
          {status === "idle" ? <LandingPage /> : <DebateStage />}
        </Suspense>
      </main>
      
      <footer className="py-6 text-center text-sm font-medium text-gray-400">
        <p>BorsaMeclisi Multi-Agent Platform &copy; 2026</p>
      </footer>
    </div>
  );
}

export default App;
