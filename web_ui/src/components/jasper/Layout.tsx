import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Cpu, Globe, Download, Activity } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';
import { tr } from '../../i18n/translations';

/**
 * Layout — the PURE VOID chrome.
 *
 *  • An ultra-thin, near-invisible top bar: brand + connection dot + language.
 *    No guardian pills, no vision button, no ambient pill, no wake button —
 *    those are all voice / gesture / Ctrl+K driven now.
 *  • An ultra-thin footer: version + clock, low opacity.
 *  • Everything else is the Arc Reactor heart in the centre (CommandCenter).
 */
export default function Layout() {
  const { lang, toggleLang, wsConnected, systemStats, systemVersion } = useJasperStore();
  const [installPrompt, setInstallPrompt] = useState<{ prompt: () => Promise<void> } | null>(null);
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    const onPwa = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as unknown as { prompt: () => Promise<void> });
    };
    window.addEventListener('beforeinstallprompt', onPwa);
    return () => {
      clearInterval(t);
      window.removeEventListener('beforeinstallprompt', onPwa);
    };
  }, []);

  return (
    <div className="min-h-screen bg-void text-zinc-100 flex flex-col">
      {/* ── Ultra-thin, near-invisible top bar (Pure Void) ───────────────── */}
      <header className="sticky top-0 z-30 border-b border-white/5 bg-black/40 backdrop-blur-md">
        <div className="mx-auto flex h-9 items-center gap-2 px-2 overflow-x-auto scrollbar-none opacity-70 hover:opacity-100 transition" style={{ flexWrap: 'nowrap', minWidth: 0 }}>
          {/* Brand */}
          <span className="flex items-center gap-2 font-bold tracking-[0.2em] accent-text" style={{ fontFamily: 'Orbitron, sans-serif' }}>
            <Cpu className="w-3.5 h-3.5" />
            <span dir="ltr" className="text-xs">J.A.S.P.E.R.</span>
          </span>

          {/* Connection (tiny, calm) */}
          <span className={`flex items-center gap-1.5 text-[9px] px-2 py-0.5 rounded-full border ${wsConnected ? 'border-emerald-500/40 text-emerald-300/80' : 'border-zinc-800 text-zinc-600'}`}>
            <span className={`w-1 h-1 rounded-full ${wsConnected ? 'bg-emerald-400' : 'bg-zinc-600'}`} />
            {wsConnected ? tr(lang, 'online') : tr(lang, 'offline')}
          </span>

          {/* Gate 2.5 — live backend CPU / RAM (from the WS telemetry stream) */}
          <span
            className="hidden sm:flex items-center gap-1.5 text-[9px] font-mono tabular-nums text-zinc-500"
            title={lang === 'ar' ? 'معالج / ذاكرة الخادم' : 'Backend CPU / RAM'}
          >
            <Activity className="w-3 h-3 text-zinc-600" />
            <span dir="ltr">
              {systemStats.cpu_pct != null ? `CPU ${systemStats.cpu_pct.toFixed(0)}%` : 'CPU —'}
            </span>
            <span dir="ltr">
              {systemStats.ram_pct != null ? `RAM ${systemStats.ram_pct.toFixed(0)}%` : 'RAM —'}
            </span>
          </span>

          {/* Gate 2.5 — live date & time, ticking every second */}
          <span className="hidden md:inline text-[9px] font-mono tabular-nums text-zinc-500" dir="ltr">
            {now.toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en-GB', { weekday: 'short', day: '2-digit', month: 'short' })}
          </span>

          {/* Gate 2.5 — backend version badge */}
          {systemVersion && (
            <span className="hidden lg:inline text-[8px] font-mono tracking-[0.15em] text-zinc-600 border border-zinc-800/80 rounded px-1.5 py-px" dir="ltr">
              {systemVersion}
            </span>
          )}

          <span className="flex-1" />

          {installPrompt && (
            <button
              onClick={() => { installPrompt.prompt(); setInstallPrompt(null); }}
              className="flex items-center gap-1 px-2 py-1 rounded-md border border-emerald-500/50 text-emerald-300 text-[10px]"
            >
              <Download className="w-3 h-3" />
              <span className="hidden sm:inline">{tr(lang, 'installApp')}</span>
            </button>
          )}

          {/* Language toggle (AR/EN with proper RTL) */}
          <button
            onClick={toggleLang}
            title={lang === 'ar' ? 'Switch to English' : 'التبديل إلى العربية'}
            className="flex items-center gap-1 px-2 py-1 rounded-md border border-zinc-800 text-[10px] text-zinc-400 hover:border-[var(--jasper-accent)]"
          >
            <Globe className="w-3 h-3 accent-text" />
            <span>{lang === 'ar' ? 'EN' : 'عربي'}</span>
          </button>
        </div>
      </header>

      {/* ── Main content (the pure void + Arc Reactor) ── */}
      <main className="flex-1 w-full mx-auto"><Outlet /></main>

      {/* ── Ultra-thin footer ── */}
      <footer className="border-t border-white/5 py-1 px-4 text-[9px] text-zinc-600 flex justify-between items-center opacity-60">
        <span>J.A.S.P.E.R. · {tr(lang, 'subtitle')}</span>
        <span className="font-mono tabular-nums">{now.toLocaleTimeString()}</span>
      </footer>
    </div>
  );
}
