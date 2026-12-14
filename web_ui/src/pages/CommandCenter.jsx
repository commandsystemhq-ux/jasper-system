import { useRef, useEffect, useState } from 'react';
import { Send, Globe, Sparkles, Terminal, CheckCircle2, Wrench, Mic, MicOff, MessageSquare, ChevronDown, ChevronUp, Fingerprint } from 'lucide-react';
import ArcReactor from '../components/ArcReactor.jsx';
import { useJasperStore, MOOD_THEMES } from '../stores/useJasperStore.js';
import { moodLabel } from '../lib/moodEngine.js';
import { tr } from '../i18n/translations.js';
import { enrollVoiceprint } from '../hooks/useVoice.js';

/**
 * VoiceEnrollCapsule — small elegant capsule under the mic.
 *  • voiceEnrolled === false → "سجّل بصمتك الصوتية (4 ث)" (records 4s → /api/voice/enroll)
 *  • voiceEnrolled === true  → "بصمة يوسف مفعّلة" (green, quiet)
 *  • null (unknown)          → hidden
 */
function VoiceEnrollCapsule() {
  const { lang, voiceEnrolled, setVoiceEnrolled, addToast } = useJasperStore();
  const [recording, setRecording] = useState(false);
  const [progress, setProgress] = useState(0);

  if (voiceEnrolled === true) {
    return (
      <div className="flex items-center gap-1.5 text-[10px] text-emerald-300/90 border border-emerald-500/30 bg-emerald-500/10 rounded-full px-3 py-1">
        <Fingerprint className="w-3 h-3" />
        {lang === 'ar' ? 'بصمة يوسف مفعّلة' : 'Youssef voiceprint active'}
      </div>
    );
  }
  if (voiceEnrolled !== false) return null;

  const startEnroll = async () => {
    if (recording) return;
    setRecording(true);
    setProgress(0);
    try {
      await enrollVoiceprint({ seconds: 4, onProgress: setProgress });
      setVoiceEnrolled(true);
      addToast('success', lang === 'ar' ? 'تم تسجيل البصمة — قفل الصوت مفعّل' : 'Voiceprint enrolled — voice lock active');
    } catch (e) {
      addToast('error', lang === 'ar' ? `فشل التسجيل: ${e.message}` : `Enroll failed: ${e.message}`);
    } finally {
      setRecording(false);
    }
  };

  return (
    <button
      onClick={startEnroll}
      disabled={recording}
      className="flex items-center gap-1.5 text-[10px] text-[var(--jasper-accent)] border border-[var(--jasper-accent)]/40 bg-black/40 rounded-full px-3 py-1 hover:bg-[var(--jasper-accent)]/10 transition disabled:opacity-80"
    >
      <Fingerprint className={`w-3 h-3 ${recording ? 'animate-pulse' : ''}`} />
      {recording
        ? `${lang === 'ar' ? 'جارٍ التسجيل…' : 'Recording…'} ${Math.round(progress * 100)}%`
        : lang === 'ar' ? 'سجّل بصمتك الصوتية (4 ث)' : 'Record your voiceprint (4s)'}
    </button>
  );
}

/**
 * Waveform — a live audio waveform. The intensity follows the voice state:
 *   idle → calm flat bars · listening → medium · thinking → pulsing · speaking → full
 */
function Waveform({ state }) {
  const BARS = 32;
  const intensity = { idle: 0.22, listening: 0.65, thinking: 0.5, speaking: 0.95 }[state] ?? 0.22;
  return (
    <div className="flex items-end justify-center gap-[3px] h-9" aria-hidden="true">
      {Array.from({ length: BARS }).map((_, i) => (
        <span
          key={i}
          className="w-[3px] rounded-full"
          style={{
            height: '100%',
            transformOrigin: 'bottom',
            background: 'var(--jasper-accent)',
            boxShadow: '0 0 6px var(--jasper-glow)',
            opacity: intensity,
            animation: `wave ${(0.55 + (i % 6) * 0.13).toFixed(2)}s ease-in-out ${(-(i * 0.06)).toFixed(2)}s infinite alternate`,
          }}
        />
      ))}
    </div>
  );
}

/**
 * VoiceStatus — the current voice state + auto-mood, shown under the reactor.
 */
function VoiceStatus() {
  const { voiceState, mood, moodAuto, lang, voiceEnabled, activeJobs, reactorState } = useJasperStore();
  // While ANY background job runs (true multi-tasking) the badge stays "يفكر" —
  // chat & mic remain fully open, Youssef can talk about anything else meanwhile.
  const thinking = activeJobs.length > 0 || reactorState === 'thinking';
  const effectiveState = thinking ? 'thinking' : voiceState;
  const stateLabel = {
    idle:      lang === 'ar' ? 'بانتظار' : 'STANDBY',
    listening: lang === 'ar' ? 'يستمع' : 'LISTENING',
    thinking:  lang === 'ar' ? 'يفكر' : 'THINKING',
    speaking:  lang === 'ar' ? 'يتحدث' : 'SPEAKING',
  }[effectiveState] || (lang === 'ar' ? 'بانتظار' : 'STANDBY');

  return (
    <div className="flex items-center gap-3 text-xs">
      <span className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${effectiveState === 'idle' ? 'border-zinc-700 text-zinc-400' : 'border-[var(--jasper-accent)]/60 accent-text bg-[var(--jasper-accent)]/10'}`}>
        <span className={`w-1.5 h-1.5 rounded-full ${effectiveState === 'idle' ? 'bg-zinc-500' : 'bg-[var(--jasper-accent)] animate-pulse'}`} />
        {stateLabel}
      </span>
      <span className="flex items-center gap-1.5 text-zinc-400">
        <span className="w-2.5 h-2.5 rounded-full" style={{ background: MOOD_THEMES[mood]?.color, boxShadow: `0 0 8px ${MOOD_THEMES[mood]?.glow}` }} />
        {moodLabel(mood, lang)}
        {moodAuto && <span className="text-[9px] px-1.5 py-0.5 rounded border border-zinc-700 text-zinc-500 uppercase tracking-wider">auto</span>}
      </span>
      {voiceEnabled && <span className="text-[10px] text-emerald-400/80 flex items-center gap-1"><Mic className="w-3 h-3" />{lang === 'ar' ? 'المايك نشط' : 'mic live'}</span>}
    </div>
  );
}

export default function CommandCenter() {
  const { lang, messages, activeJobs, sendChat, voiceEnabled, setVoiceEnabled, voiceState } = useJasperStore();
  const [input, setInput] = useState('');
  const [webSearch, setWebSearch] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    if (chatOpen) bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, activeJobs.length, chatOpen]);

  const sendPrompt = async (txt) => {
    const clean = (txt ?? input).trim();
    if (!clean) return; // NO lock: chat stays open even while jobs run in the background
    if (txt === undefined) setInput('');
    await sendChat(clean, webSearch);
  };

  const lastMsg = messages[messages.length - 1];

  return (
    <div className="h-[calc(100vh-104px)] flex flex-col items-center justify-center gap-4 px-4 py-4 overflow-hidden">
      {/* ── The heart: a big, live Arc Reactor ── */}
      <div className="relative">
        <ArcReactor
          size="min(46vw, 38vh, 400px)"
          talking={voiceState === 'speaking' || activeJobs.length > 0}
        />
      </div>

      {/* ── Live waveform + voice/mood status ── */}
      <Waveform state={voiceState} />
      <VoiceStatus />

      {/* ── Clear, prominent mic button ── */}
      <button
        onClick={() => setVoiceEnabled(!voiceEnabled)}
        title={voiceEnabled ? (lang === 'ar' ? 'إيقاف المايك' : 'Stop mic') : (lang === 'ar' ? 'تحدث مع J.A.S.P.E.R.' : 'Talk to J.A.S.P.E.R.')}
        className={`group relative flex items-center justify-center w-16 h-16 rounded-full border-2 transition-all duration-300
          ${voiceEnabled
            ? 'border-[var(--jasper-accent)] accent-text bg-[var(--jasper-accent)]/15 shadow-[0_0_25px_var(--jasper-glow)]'
            : 'border-zinc-700 text-zinc-400 hover:border-[var(--jasper-accent)] hover:accent-text'}`}
      >
        {voiceEnabled && <span className="absolute inset-0 rounded-full border-2 border-[var(--jasper-accent)] opacity-40 animate-ping" />}
        {voiceEnabled ? <Mic className="w-7 h-7" /> : <MicOff className="w-7 h-7" />}
      </button>
      <p className="text-[11px] text-zinc-500 -mt-1">
        {voiceEnabled
          ? (lang === 'ar' ? 'أنا أسمعك… قل "افتح الورشة" أو "أخبار الأمان"' : 'Listening… say "open the workshop" or "security news"')
          : (lang === 'ar' ? 'اضغط المايك وتحدث' : 'Tap the mic and speak')}
      </p>

      {/* ── Voice Lock: Youssef's REAL voiceprint capsule ── */}
      <VoiceEnrollCapsule />

      {/* ── Collapsible chat capsule (voice-first, text optional) ── */}
      <div className={`w-full max-w-2xl transition-all duration-300 ${chatOpen ? 'mt-2' : ''}`}>
        {/* Capsule handle */}
        <button
          onClick={() => setChatOpen((v) => !v)}
          className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl border border-zinc-800 bg-zinc-950/80 backdrop-blur-md hover:border-[var(--jasper-accent)]/60 transition"
        >
          <MessageSquare className="w-4 h-4 accent-text" />
          <span className="text-xs font-semibold accent-text tracking-wide">J.A.S.P.E.R.</span>
          <span className="flex-1 text-[11px] text-zinc-500 truncate text-start">
            {lastMsg ? `${lastMsg.role === 'user' ? (lang === 'ar' ? 'أنت' : 'You') : (lang === 'ar' ? 'جاسبر' : 'Jasper')}: ${lastMsg.text.slice(0, 60)}` : (lang === 'ar' ? 'الشات النصي الاختياري' : 'Optional text chat')}
          </span>
          {activeJobs.length > 0 && (
            <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full border border-[var(--jasper-accent)]/60 accent-text bg-[var(--jasper-accent)]/10">
              <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" />
              {lang === 'ar' ? `${activeJobs.length} مهمة شغالة` : `${activeJobs.length} job${activeJobs.length > 1 ? 's' : ''} running`}
            </span>
          )}
          {chatOpen ? <ChevronDown className="w-4 h-4 text-zinc-500" /> : <ChevronUp className="w-4 h-4 text-zinc-500" />}
        </button>

        {/* Expanded chat drawer */}
        {chatOpen && (
          <div className="mt-2 rounded-xl border border-zinc-800 bg-zinc-950/95 backdrop-blur-md overflow-hidden hud-glow">
            <div className="max-h-72 overflow-y-auto p-3 space-y-2.5">
              {messages.map((m, i) => (
                <div key={i} className={`p-3 rounded-lg text-[13px] max-w-[92%] ${m.role === 'user' ? 'bg-zinc-900 border border-zinc-700 ms-auto' : 'bg-[var(--jasper-accent)]/10 border border-[var(--jasper-accent)]/30 me-auto'}`}>
                  <div className="text-[10px] text-zinc-400 mb-1 flex items-center gap-2">
                    <span className="font-bold">{m.role === 'user' ? (lang === 'ar' ? 'يوسف' : 'YOUSSEF') : 'J.A.S.P.E.R.'}</span>
                    <span>{m.ts}</span>
                  </div>
                  {Array.isArray(m.steps) && m.steps.length > 0 && (
                    <div className="mb-2 space-y-1 border-b border-zinc-800/80 pb-2">
                      {m.steps.map((st, idx) => (
                        <div key={idx} className="bg-black/50 rounded px-2 py-1">
                          <div className="text-[11px] font-mono flex items-center gap-1.5 text-emerald-300">
                            <Wrench className="w-3 h-3 shrink-0" /><span className="font-bold">{st.tool}</span>
                            <span className="text-zinc-400 truncate">{JSON.stringify(st.args)}</span>
                            <CheckCircle2 className="w-3 h-3 ms-auto shrink-0" />
                          </div>
                          {st.result && <pre className="text-[10px] text-zinc-400 pt-1 whitespace-pre-wrap">{st.result}</pre>}
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="whitespace-pre-wrap leading-relaxed">{m.text}</div>
                </div>
              ))}
              {activeJobs.length > 0 && (
                <div className="flex items-center gap-2 text-xs accent-text animate-pulse p-2">
                  <Terminal className="w-4 h-4" /> {lang === 'ar' ? 'جاسبر بيشغل مهام في الخلفية — تقدر تكلمه في أي حاجة تانية' : 'J.A.S.P.E.R. is running background jobs — talk to him about anything'}
                </div>
              )}
              <div ref={bottomRef} />
            </div>

            <form onSubmit={(e) => { e.preventDefault(); sendPrompt(); }} className="flex gap-2 p-3 border-t border-zinc-800">
              <button
                type="button"
                onClick={() => setWebSearch(!webSearch)}
                title={tr(lang, 'webSearch')}
                className={`px-3 rounded-lg border flex items-center ${webSearch ? 'border-[var(--jasper-accent)] accent-text bg-[var(--jasper-accent)]/15' : 'border-zinc-800 text-zinc-400'}`}
              >
                <Globe className="w-4 h-4" />
              </button>
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={tr(lang, 'askPlaceholder')}
                className="flex-1 bg-black border border-zinc-700 focus:border-[var(--jasper-accent)] rounded-lg px-3 py-2.5 text-sm outline-none"
              />
              <button
                type="submit"
                className="px-4 py-2.5 rounded-lg bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text flex items-center gap-2 text-sm font-bold"
              >
                <Send className="w-4 h-4" />
              </button>
            </form>
          </div>
        )}
      </div>
    </div>
  );
}
