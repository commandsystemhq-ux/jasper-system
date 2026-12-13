import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Send, Globe, Sparkles, Cpu, Flame, HardDrive, Activity, Smile } from 'lucide-react';
import ArcReactor from '../components/ArcReactor.jsx';
import OrbitalModules from '../components/OrbitalModules.jsx';
import { useJasperStore } from '../stores/useJasperStore.js';
import { tr } from '../i18n/translations.js';
import { speakText } from '../hooks/useVoice.js';

export default function CommandCenter() {
  const { lang, isAwake, reactorState, systemStats, feed, messages, chatLoading, sendChat, sharedMemories, insideJokes, training, setRoutineModal } = useJasperStore();
  const [input, setInput] = useState('');
  const [webSearch, setWebSearch] = useState(false);
  const navigate = useNavigate();

  const handleSend = async (e) => {
    e?.preventDefault();
    const txt = input.trim();
    if (!txt) return;
    setInput('');
    const lower = txt.toLowerCase();
    if (lower.includes('افتح الورشة') || lower.includes('open workshop')) return navigate('/workshop');
    if (lower.includes('صباح الخير')) return setRoutineModal('morning');
    if (lower.includes('نام')) return setRoutineModal('evening');
    const rep = await sendChat(txt, webSearch);
    if (useJasperStore.getState().voiceEnabled) speakText(rep.slice(0, 180), lang);
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 flex items-center gap-3"><Flame className="w-5 h-5 accent-text" /><div><div className="text-[11px] text-zinc-400">{tr(lang, 'gpuTemp')}</div><div className="text-sm font-bold">{systemStats?.gpu?.temp_c ?? 33}°C</div></div></div>
        <div className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 flex items-center gap-3"><HardDrive className="w-5 h-5 accent-text" /><div><div className="text-[11px] text-zinc-400">{tr(lang, 'vram')}</div><div className="text-sm font-bold">{Math.round((systemStats?.gpu?.vram_used_mb ?? 19093)/1024)} / 46 GB</div></div></div>
        <div className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 flex items-center gap-3"><Cpu className="w-5 h-5 accent-text" /><div><div className="text-[11px] text-zinc-400">{tr(lang, 'ram')}</div><div className="text-sm font-bold">{systemStats?.ram_pct ?? 4.9}%</div></div></div>
        <div className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 flex items-center gap-3 cursor-pointer hover:border-[var(--jasper-accent)]" onClick={() => navigate('/training')}><Activity className="w-5 h-5 accent-text" /><div><div className="text-[11px] text-zinc-400">{tr(lang, 'training')}</div><div className="text-sm font-bold">{training.running ? `${training.progress}%` : 'QLoRA Ready'}</div></div></div>
      </div>
      <div className="grid lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-5 relative rounded-xl border border-zinc-800 bg-zinc-950/90 p-4 flex flex-col items-center justify-center min-h-[340px] hud-glow">
          <div className={`transition-all duration-500 ${!isAwake ? 'opacity-25 scale-75' : reactorState === 'thinking' ? 'animate-pulse scale-105' : ''}`}><ArcReactor isAwake={isAwake} state={reactorState} /></div>
          <div className="mt-3 text-xs uppercase tracking-widest accent-text font-mono">{isAwake ? `CORE: ${reactorState.toUpperCase()}` : tr(lang, 'sleeping')}</div>
          <div className="w-full mt-4"><OrbitalModules /></div>
        </div>
        <div className="lg:col-span-7 flex flex-col gap-4">
          <div className="rounded-xl border border-zinc-800 bg-zinc-950/90 p-4 flex flex-col h-[340px]">
            <div className="flex items-center justify-between border-b border-zinc-800 pb-2 mb-3">
              <span className="text-sm font-bold accent-text flex items-center gap-2"><Sparkles className="w-4 h-4" /> J.A.S.P.E.R. Neural Link</span>
              <button onClick={() => setWebSearch(!webSearch)} className={`text-xs px-2 py-1 rounded border flex items-center gap-1 ${webSearch ? 'border-[var(--jasper-accent)] accent-text bg-[var(--jasper-accent)]/15' : 'border-zinc-800 text-zinc-400'}`}><Globe className="w-3.5 h-3.5" />{tr(lang, 'webSearch')}</button>
            </div>
            <div className="flex-1 overflow-y-auto space-y-2.5 pe-1">
              {messages.map((m, i) => (<div key={i} className={`p-2.5 rounded-lg text-sm ${m.role === 'user' ? 'bg-zinc-900 border border-zinc-800 ms-6' : 'bg-[var(--jasper-accent)]/10 border border-[var(--jasper-accent)]/30 me-6'}`}><div className="text-[10px] text-zinc-400 mb-1">{m.role === 'user' ? 'YOUSSEF' : 'J.A.S.P.E.R.'} · {m.ts}</div><div className="whitespace-pre-wrap leading-relaxed">{m.text}</div></div>))}
              {chatLoading && <div className="text-xs accent-text animate-pulse">J.A.S.P.E.R. is thinking on L40S...</div>}
            </div>
            <form onSubmit={handleSend} className="mt-3 flex gap-2"><input value={input} onChange={(e) => setInput(e.target.value)} placeholder={tr(lang, 'askPlaceholder')} className="flex-1 bg-black border border-zinc-700 focus:border-[var(--jasper-accent)] rounded-lg px-3 py-2 text-sm outline-none" /><button type="submit" disabled={chatLoading} className="px-4 py-2 rounded-lg bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text flex items-center gap-1 text-sm font-semibold"><Send className="w-4 h-4" />{tr(lang, 'send')}</button></form>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-3"><div className="text-xs font-bold accent-text mb-2">{lang === 'ar' ? 'النشاط الحي' : 'Live Feed'}</div><div className="space-y-1.5 text-xs text-zinc-400">{(feed.length ? feed.slice(0, 4) : [{ id: 1, ts: 'NOW', text: 'L40S Core Armed (0.35s)' }]).map((f) => (<div key={f.id} className="flex justify-between gap-2 border-b border-zinc-900 pb-1"><span className="truncate">{f.text}</span><span className="font-mono text-[10px]">{f.ts}</span></div>))}</div></div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-3"><div className="text-xs font-bold accent-text mb-2 flex items-center gap-1"><Smile className="w-3.5 h-3.5" /> {lang === 'ar' ? 'ذكريات ونكت داخلية' : 'Shared Memories'}</div><div className="space-y-1.5 text-xs text-zinc-300"><div>• {sharedMemories[0]?.text}</div><div className="text-amber-300/90">• {insideJokes[0]?.joke}</div></div></div>
          </div>
        </div>
      </div>
    </div>
  );
}
