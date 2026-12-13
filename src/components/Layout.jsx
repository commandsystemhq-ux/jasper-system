import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Cpu, Globe, Mic, MicOff, Sun, Moon, Search, Download, Activity } from 'lucide-react';
import { useJasperStore, MOOD_THEMES } from '../stores/useJasperStore.js';
import { tr } from '../i18n/translations.js';

export default function Layout() {
  const { lang, toggleLang, mood, setMood, isAwake, setAwake, wsConnected, systemStats, voiceEnabled, setVoiceEnabled, setPaletteOpen, setRoutineModal } = useJasperStore();
  const [installPrompt, setInstallPrompt] = useState(null);
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    const onPwa = (e) => { e.preventDefault(); setInstallPrompt(e); };
    window.addEventListener('beforeinstallprompt', onPwa);
    return () => { clearInterval(t); window.removeEventListener('beforeinstallprompt', onPwa); };
  }, []);

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-zinc-100 flex flex-col">
      {/* TopBar */}
      <header className="sticky top-0 z-30 border-b border-zinc-800/80 bg-black/85 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-3 py-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-2 font-bold tracking-wider accent-text"><Cpu className="w-5 h-5" /><span style={{ fontFamily: 'Orbitron, sans-serif' }}>{tr(lang, 'brand')}</span></span>
            <span className={`text-[10px] px-2 py-0.5 rounded border ${wsConnected ? 'border-emerald-500/60 text-emerald-300 bg-emerald-500/10' : 'border-zinc-700 text-zinc-400'}`}><Activity className="w-3 h-3 inline me-1" />{wsConnected ? tr(lang, 'online') : tr(lang, 'offline')}</span>
            <span className="hidden md:inline text-[11px] text-zinc-400 font-mono">L40S {systemStats?.gpu?.temp_c ?? 33}°C · {Math.round((systemStats?.gpu?.vram_used_mb ?? 19000)/1024)}/46GB</span>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <div className="hidden sm:flex items-center gap-1 border border-zinc-800 rounded px-1.5 py-1 bg-zinc-950">
              {Object.entries(MOOD_THEMES).map(([k, v]) => (<button key={k} onClick={() => setMood(k)} title={tr(lang, `moods.${k}`)} className={`w-3.5 h-3.5 rounded-full transition ${mood === k ? 'ring-2 ring-white scale-110' : 'opacity-50 hover:opacity-100'}`} style={{ background: v.color }} />))}
            </div>
            <button onClick={() => setPaletteOpen(true)} className="px-2 py-1 text-xs border border-zinc-800 rounded hover:border-[var(--jasper-accent)] flex items-center gap-1 text-zinc-300"><Search className="w-3.5 h-3.5" /><span className="hidden md:inline">{tr(lang, 'paletteHint')}</span></button>
            <button onClick={() => setVoiceEnabled(!voiceEnabled)} className={`p-1.5 rounded border ${voiceEnabled ? 'border-[var(--jasper-accent)] accent-text bg-[var(--jasper-accent)]/15' : 'border-zinc-800 text-zinc-400'}`}>{voiceEnabled ? <Mic className="w-4 h-4" /> : <MicOff className="w-4 h-4" />}</button>
            <button onClick={() => { if (isAwake) { setRoutineModal('evening'); } else { setAwake(true); setRoutineModal('morning'); } }} className="p-1.5 rounded border border-zinc-800 text-zinc-300 hover:border-[var(--jasper-accent)]">{isAwake ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4 text-amber-400" />}</button>
            <button onClick={toggleLang} className="px-2 py-1 text-xs border border-zinc-800 rounded hover:border-[var(--jasper-accent)] flex items-center gap-1"><Globe className="w-3.5 h-3.5 accent-text" /><span>{lang === 'ar' ? 'EN' : 'عربي'}</span></button>
            {installPrompt && (<button onClick={() => { installPrompt.prompt(); setInstallPrompt(null); }} className="px-2 py-1 text-xs border border-emerald-500/60 text-emerald-300 rounded flex items-center gap-1"><Download className="w-3.5 h-3.5" />{tr(lang, 'installApp')}</button>)}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-3 py-4"><Outlet /></main>

      {/* BottomBar */}
      <footer className="border-t border-zinc-900 py-2 px-4 text-[11px] text-zinc-500 flex justify-between items-center max-w-7xl w-full mx-auto">
        <span>J.A.S.P.E.R. v3.1 · {tr(lang, 'subtitle')}</span>
        <span className="font-mono">{now.toLocaleTimeString()}</span>
      </footer>
    </div>
  );
}
