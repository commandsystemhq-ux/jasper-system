import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Cpu, Globe, Sun, Moon, Download, Activity } from 'lucide-react';
import { useJasperStore, GUARDIANS } from '../stores/useJasperStore.js';
import { tr } from '../i18n/translations.js';

/**
 * GuardianPulse — the silent background agents (swarm / security / skills /
 * memory) that run AUTONOMOUSLY. A tiny, calm pulse — no buttons, no clicks.
 * Hovering reveals what each guardian is doing.
 */
function GuardianPulse() {
  const { guardians, lang } = useJasperStore();
  const icons = { swarm: '⬡', security: '⊕', skills: '✦', memory: '▤' };
  return (
    <div
      className="hidden md:flex items-center gap-2.5 px-3.5 py-1 rounded-full border border-zinc-800/80 bg-black/40"
      title={lang === 'ar' ? 'الحراس الصامتون — يعملون تلقائياً في الخلفية' : 'Silent guardians — running autonomously in the background'}
    >
      <span className="text-[9px] uppercase tracking-[0.2em] text-zinc-500">
        {lang === 'ar' ? 'حراس' : 'Guardians'}
      </span>
      {GUARDIANS.map((g) => {
        const on = guardians[g.id];
        return (
          <span
            key={g.id}
            className="relative flex items-center justify-center w-4 h-4"
            title={`${g.label[lang]} — ${on ? (lang === 'ar' ? 'نشط' : 'active') : (lang === 'ar' ? 'خامل' : 'idle')}`}
          >
            {on && (
              <span
                className="absolute inset-0 rounded-full opacity-40 animate-ping"
                style={{ background: 'var(--jasper-accent)' }}
              />
            )}
            <span
              className={`relative text-[11px] leading-none transition ${on ? 'accent-text' : 'text-zinc-700'}`}
              style={on ? { textShadow: '0 0 8px var(--jasper-glow)' } : undefined}
            >
              {icons[g.id]}
            </span>
          </span>
        );
      })}
    </div>
  );
}

export default function Layout() {
  const { lang, toggleLang, isAwake, setRoutineModal, wsConnected, systemStats, visionActive, setVisionActive } = useJasperStore();
  const [installPrompt, setInstallPrompt] = useState(null);
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    const onPwa = (e) => { e.preventDefault(); setInstallPrompt(e); };
    window.addEventListener('beforeinstallprompt', onPwa);
    return () => { clearInterval(t); window.removeEventListener('beforeinstallprompt', onPwa); };
  }, []);

  const gpu = systemStats?.gpu || {};
  const vramGb = Math.round((gpu.vram_used_mb ?? 19000) / 1024);

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-zinc-100 flex flex-col">
      {/* ── Thin, elegant top bar ───────────────────────────────────────── */}
      <header className="sticky top-0 z-30 border-b border-zinc-800/60 bg-black/80 backdrop-blur-md">
        <div className="mx-auto flex h-11 items-center gap-3 px-3">
          {/* Brand */}
          <span className="flex items-center gap-2 font-bold tracking-[0.18em] accent-text" style={{ fontFamily: 'Orbitron, sans-serif' }}>
            <Cpu className="w-4 h-4" />
            <span dir="ltr" className="text-sm">J.A.S.P.E.R.</span>
          </span>

          {/* Connection + real nvidia-smi */}
          <span className={`flex items-center gap-1.5 text-[10px] px-2 py-0.5 rounded-full border ${wsConnected ? 'border-emerald-500/50 text-emerald-300 bg-emerald-500/10' : 'border-zinc-700 text-zinc-400'}`}>
            <Activity className="w-3 h-3" />
            {wsConnected ? tr(lang, 'online') : tr(lang, 'offline')}
          </span>
          <span className="hidden lg:inline text-[10px] text-zinc-500 font-mono tabular-nums">
            L40S {gpu.temp_c != null ? `${gpu.temp_c}°C` : '—'} · {vramGb}/46GB
          </span>

          {/* Silent guardians pulse */}
          <GuardianPulse />

          <span className="flex-1" />

          {/* Hidden-camera vision HUD (tiny, elegant — click to re-arm when locked) */}
          <button
            onClick={() => setVisionActive(!visionActive)}
            title={visionActive
              ? (lang === 'ar' ? 'الكاميرا الخفية نشطة — قبضة ثم فتح مرتين = قفل' : 'Hidden camera live — Fist→Open ×2 = lock')
              : (lang === 'ar' ? 'الكاميرا مقفلة — اضغط للتشغيل' : 'Camera locked — click to enable')}
            className={`flex items-center gap-1.5 text-[10px] px-2 py-0.5 rounded-full border transition ${visionActive ? 'border-emerald-500/50 text-emerald-300 bg-emerald-500/10' : 'border-zinc-700 text-zinc-500 hover:text-zinc-300'}`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${visionActive ? 'bg-emerald-400 animate-pulse' : 'bg-zinc-600'}`} />
            <span className="hidden sm:inline">{visionActive ? (lang === 'ar' ? 'الرؤية نشطة' : 'Vision ON') : (lang === 'ar' ? 'الرؤية متوقفة' : 'Vision OFF')}</span>
          </button>

          {/* Voice: NO manual button — the mic listens continuously in the
              background (Continuous Ambient Listening). The tiny pulse below
              is a status indicator only, not a control. */}
          <span
            className="flex items-center gap-1.5 text-[10px] px-2 py-0.5 rounded-full border border-[var(--jasper-accent)]/40 accent-text bg-[var(--jasper-accent)]/10"
            title={lang === 'ar' ? 'المايك يسمع دائماً في الخلفية بصمت' : 'Ambient listening — always on, silent'}
          >
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" />
            <span className="hidden sm:inline">{lang === 'ar' ? 'استماع دائم' : 'Ambient'}</span>
          </span>

          {/* Awake / sleep toggle (small, subtle) */}
          <button
            onClick={() => {
              const st = useJasperStore.getState();
              if (isAwake) { setRoutineModal('evening'); }
              else { st.triggerWake('manual'); }
            }}
            title={isAwake ? (lang === 'ar' ? 'وضع السكون' : 'Sleep') : (lang === 'ar' ? 'استيقاظ' : 'Wake')}
            className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:border-[var(--jasper-accent)]"
          >
            {isAwake ? <Moon className="w-3.5 h-3.5" /> : <Sun className="w-3.5 h-3.5 text-amber-400" />}
          </button>

          {/* Language toggle (AR/EN with proper RTL) */}
          <button
            onClick={toggleLang}
            title={lang === 'ar' ? 'Switch to English' : 'التبديل إلى العربية'}
            className="flex items-center gap-1 px-2 py-1 rounded-md border border-zinc-800 text-[11px] text-zinc-300 hover:border-[var(--jasper-accent)]"
          >
            <Globe className="w-3.5 h-3.5 accent-text" />
            <span>{lang === 'ar' ? 'EN' : 'عربي'}</span>
          </button>

          {installPrompt && (
            <button
              onClick={() => { installPrompt.prompt(); setInstallPrompt(null); }}
              className="flex items-center gap-1 px-2 py-1 rounded-md border border-emerald-500/50 text-emerald-300 text-[11px]"
            >
              <Download className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">{tr(lang, 'installApp')}</span>
            </button>
          )}
        </div>
      </header>

      {/* ── Main content ── */}
      <main className="flex-1 w-full mx-auto"><Outlet /></main>

      {/* ── Minimal footer ── */}
      <footer className="border-t border-zinc-900/60 py-1.5 px-4 text-[10px] text-zinc-500 flex justify-between items-center">
        <span>J.A.S.P.E.R. v3.2 · {tr(lang, 'subtitle')}</span>
        <span className="font-mono tabular-nums">{now.toLocaleTimeString()}</span>
      </footer>
    </div>
  );
}
