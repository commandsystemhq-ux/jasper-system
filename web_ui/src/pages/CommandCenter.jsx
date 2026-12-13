import { useRef, useEffect, useState } from 'react';
import { Send, Globe, Sparkles, Terminal, CheckCircle2, Wrench } from 'lucide-react';
import { useJasperStore } from '../stores/useJasperStore.js';
import { tr } from '../i18n/translations.js';

export default function CommandCenter() {
  const { lang, wsConnected, systemStats, messages, chatLoading, sendChat } = useJasperStore();
  const [input, setInput] = useState('');
  const [webSearch, setWebSearch] = useState(false);
  const bottomRef = useRef(null);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages, chatLoading]);

  const sendPrompt = async (txt) => {
    const clean = (txt ?? input).trim();
    if (!clean || chatLoading) return;
    if (txt === undefined) setInput('');
    await sendChat(clean, webSearch);
  };

  const chips = lang === 'ar' ? [
    '\u0627\u0641\u062d\u0635 \u0645\u0644\u0641\u0627\u062a \u0627\u0644\u0645\u0648\u0642\u0639 \u0641\u064a web_ui/src \u0648\u0642\u0648\u0644\u064a \u062d\u0627\u0644\u062a\u0647\u0627',
    '\u0627\u0642\u0631\u0623 jasper_core/voice_engine.py \u0648\u0634\u063a\u0644 \u0635\u0648\u062a \u0645\u062d\u0645\u062f \u0641\u064a \u0627\u0644\u0645\u0648\u0642\u0639',
    '\u0639\u062f\u0644 \u062a\u0635\u0645\u064a\u0645 \u0627\u0644\u0645\u0648\u0642\u0639 \u0648\u062d\u0633\u0646\u0647 \u0648\u0627\u0631\u0641\u0639 \u0639\u0644\u0649 GitHub'
  ] : ['List files in web_ui/src', 'Inspect jasper_core/voice_engine.py', 'Upgrade UI and deploy'];

  return (
    <div className="max-w-4xl mx-auto flex flex-col h-[calc(100vh-140px)] min-h-[520px] gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl bg-zinc-950 border border-zinc-800">
        <div className="flex items-center gap-2">
          <Sparkles className="w-5 h-5 accent-text" />
          <span className="font-bold text-sm accent-text">J.A.S.P.E.R. Self-Builder Chat</span>
          <span className={`text-[11px] px-2 py-0.5 rounded border ${wsConnected ? 'border-emerald-500/50 text-emerald-300 bg-emerald-500/10' : 'border-amber-500/40 text-amber-300'}`}>
            {wsConnected ? 'L40S LIVE' : 'OFFLINE'}
          </span>
        </div>
        <div className="text-xs text-zinc-400 font-mono">GPU {systemStats?.gpu?.temp_c ?? 33}C | {Math.round((systemStats?.gpu?.vram_used_mb ?? 19093)/1024)}/46GB</div>
      </div>
      <div className="flex-1 overflow-y-auto rounded-xl border border-zinc-800 bg-zinc-950/90 p-4 space-y-3 hud-glow">
        {messages.map((m, i) => (
          <div key={i} className={`p-3.5 rounded-xl text-sm max-w-[90%] ${m.role === 'user' ? 'bg-zinc-900 border border-zinc-700 ms-auto' : 'bg-[var(--jasper-accent)]/10 border border-[var(--jasper-accent)]/30 me-auto'}`}>
            <div className="text-[10px] text-zinc-400 mb-1 flex items-center gap-2"><span className="font-bold">{m.role === 'user' ? 'YOUSSEF' : 'J.A.S.P.E.R.'}</span><span>{m.ts}</span></div>
            {Array.isArray(m.steps) && m.steps.length > 0 && (
              <div className="mb-2 space-y-1 border-b border-zinc-800/80 pb-2">
                {m.steps.map((st, idx) => (
                  <div key={idx} className="text-[11px] font-mono flex items-center gap-1.5 text-emerald-300 bg-black/50 px-2 py-1 rounded">
                    <Wrench className="w-3 h-3 shrink-0" /><span className="font-bold">{st.tool}</span><span className="text-zinc-400 truncate">{JSON.stringify(st.args)}</span><CheckCircle2 className="w-3 h-3 ms-auto shrink-0" />
                  </div>
                  {st.result && <pre className="text-[10px] text-zinc-400 px-2 pb-1 whitespace-pre-wrap">{st.result}</pre>}
                ))}
              </div>
            )}
            <div className="whitespace-pre-wrap leading-relaxed">{m.text}</div>
          </div>
        ))}
        {chatLoading && <div className="flex items-center gap-2 text-xs accent-text animate-pulse p-2"><Terminal className="w-4 h-4" /> J.A.S.P.E.R. {'\u0628\u064a\u0646\u0641\u0630 \u0627\u0644\u0623\u0645\u0631...'}</div>}
        <div ref={bottomRef} />
      </div>
      <div className="flex flex-wrap gap-1.5">
        {chips.map((c, i) => (<button key={i} onClick={() => sendPrompt(c)} className="text-[11px] px-2.5 py-1 rounded-full border border-zinc-800 bg-zinc-950 text-zinc-300 hover:border-[var(--jasper-accent)]">{c}</button>))}
      </div>
      <form onSubmit={(e) => { e.preventDefault(); sendPrompt(); }} className="flex gap-2">
        <button type="button" onClick={() => setWebSearch(!webSearch)} className={`px-3 rounded-xl border flex items-center ${webSearch ? 'border-[var(--jasper-accent)] accent-text bg-[var(--jasper-accent)]/15' : 'border-zinc-800 text-zinc-400'}`}><Globe className="w-4 h-4" /></button>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={lang === 'ar' ? '\u0627\u0628\u0639\u062a \u0644\u0640 J.A.S.P.E.R. \u0623\u064a \u0623\u0645\u0631 \u0644\u062a\u0639\u062f\u064a\u0644 \u0627\u0644\u0645\u0648\u0642\u0639...' : 'Command J.A.S.P.E.R....'} className="flex-1 bg-zinc-950 border border-zinc-700 focus:border-[var(--jasper-accent)] rounded-xl px-4 py-3 text-sm outline-none" />
        <button type="submit" disabled={chatLoading} className="px-5 py-3 rounded-xl bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text flex items-center gap-2 text-sm font-bold"><Send className="w-4 h-4" />{tr(lang, 'send')}</button>
      </form>
    </div>
  );
}
