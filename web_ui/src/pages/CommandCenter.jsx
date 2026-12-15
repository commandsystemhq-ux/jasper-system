import { useRef, useEffect, useState } from 'react';
import { Send, Terminal, Fingerprint, X } from 'lucide-react';
import ArcReactor from '../components/ArcReactor.jsx';
import { SpatialHud } from '../components/SpatialHud.jsx';
import { DeepSleepScene, WakeBloom, TypewriterLine } from '../components/CinematicOverlays.jsx';
import { useJasperStore } from '../stores/useJasperStore.js';
import { speakText, speechSummary, enrollCapsule } from '../hooks/useVoice.js';

function VoiceEnrollCapsule() {
  const { lang, voiceEnrolled, setVoiceEnrolled, faceEnrolled, setFaceEnrolled, voiceLockBypass, toggleVoiceLock, addToast } = useJasperStore();
  const [recording, setRecording] = useState(false);
  const [progress, setProgress] = useState(0);
  const enrolled = voiceEnrolled === true;

  const startEnroll = async () => {
    if (recording) return;
    setRecording(true);
    setProgress(0);
    try {
      // كبسولة 10 ثواني: صوت يوسف + 4 فريمات لوجهه من الكاميرا الخفية
      const d = await enrollCapsule({ seconds: 10, onProgress: setProgress });
      if (d.voice_ok) setVoiceEnrolled(true);
      if (d.face_ok) setFaceEnrolled(true);
      addToast('success', lang === 'ar'
        ? 'تم تسجيل كبسولة الصوت والوجه — القفل المزدوج مفعّل!'
        : 'Voice + face capsule enrolled!');
    } catch (e) {
      addToast('error', lang === 'ar' ? `فشل التسجيل: ${e.message}` : `Enroll failed: ${e.message}`);
    } finally {
      setRecording(false);
    }
  };

  return (
    <div className="flex items-center gap-2 mb-3">
      {enrolled ? (
        <>
          <div className="flex items-center gap-1.5 text-xs text-emerald-300 border border-emerald-500/50 bg-emerald-500/15 rounded-lg px-3.5 py-1.5 shadow-[0_0_15px_rgba(0,255,136,0.3)]">
            <Fingerprint className="w-4 h-4" />
            <span>{lang === 'ar' ? 'بصمة الصوت والوجه مفعّلة وحصرية' : 'Voice + face lock active'}</span>
          </div>
          <button
            type="button"
            onClick={startEnroll}
            disabled={recording}
            title={lang === 'ar' ? 'إعادة تسجيل الكبسولة (10 ثواني)' : 'Re-record capsule (10s)'}
            className="text-[11px] px-2.5 py-1.5 rounded-lg border border-zinc-700 text-zinc-300 hover:text-white hover:border-zinc-500 transition disabled:opacity-50 cursor-pointer"
          >
            {lang === 'ar' ? 'إعادة التسجيل' : 'Re-record'}
          </button>
            <button
              type="button"
              onClick={toggleVoiceLock}
              className={`text-[11px] px-2.5 py-1.5 rounded-lg border transition cursor-pointer ${voiceLockBypass
                ? 'border-amber-500/60 text-amber-300 bg-amber-500/15'
                : 'border-emerald-500/40 text-emerald-300/90 bg-black/40 hover:border-emerald-400'}`}
            >
              {voiceLockBypass
                ? (lang === 'ar' ? '🔓 اختبار مفتوح (يسمع الكل)' : '🔓 Test Mode (Open)')
                : (lang === 'ar' ? '🔒 القفل مفعّل (يوسف فقط)' : '🔒 Locked (Youssef)')}
            </button>
        </>
      ) : (
        <button
          type="button"
          onClick={startEnroll}
          disabled={recording}
          className="flex items-center gap-2 text-xs text-black font-bold bg-[var(--jasper-accent)] border border-[var(--jasper-glow)] rounded-lg px-4 py-2 hover:opacity-90 transition shadow-[0_0_25px_var(--jasper-glow)] cursor-pointer disabled:opacity-50 animate-pulse"
        >
          <Fingerprint className="w-4 h-4" />
          <span>
            {recording
              ? (lang === 'ar' ? `جاري تسجيل الكبسولة… ${Math.round(progress * 100)}%` : `Recording capsule… ${Math.round(progress * 100)}%`)
              : (lang === 'ar' ? 'اضغط هنا لتسجيل كبسولتك (صوت + وجه — 10 ثواني)' : 'Record your capsule (voice + face — 10s)')}
          </span>
        </button>
      )}
    </div>
  );
}

/**
 * TerminalMessage — one line of the live execution log.
 * Prompt header (youssef@l40s / jasper@l40s) + the message text + a dark
 * technical terminal box listing every live step: tool, args, and the
 * execution result in a monospace <pre dir="ltr">.
 */
function TerminalMessage({ m, lang }) {
  const isUser = m.role === 'user';
  const steps = Array.isArray(m.steps) ? m.steps : [];
  return (
    <div>
      <div className="flex items-center gap-2 mb-1">
        <span className={`font-mono text-[11px] font-bold ${isUser ? 'text-emerald-400' : 'accent-text'}`} dir="ltr">
          {isUser ? 'youssef@l40s:~$' : 'jasper@l40s:~$'}
        </span>
        {m.ts && <span className="font-mono text-[10px] text-zinc-600" dir="ltr">{m.ts}</span>}
      </div>
      {m.text && (
        <p className="text-zinc-200 text-xs whitespace-pre-wrap break-words leading-relaxed">{m.text}</p>
      )}
      {steps.length > 0 && (
        <div className="mt-2 rounded-lg border border-zinc-800/80 bg-[#04070b] p-3 space-y-2.5" dir="ltr">
          {steps.map((st, si) => (
            <div key={si} className="font-mono text-[11px] leading-relaxed">
              <div className="text-cyan-300">
                <span className="text-zinc-600">[{String(si + 1).padStart(2, '0')}]</span>
                <span className="text-zinc-500"> ▸ </span>
                <span className="font-bold">{st.tool || 'tool'}</span>
              </div>
              {st.args != null && st.args !== '' && (
                <div className="text-zinc-500 truncate">
                  <span className="text-zinc-600">args:</span>{' '}
                  {typeof st.args === 'string' ? st.args : JSON.stringify(st.args)}
                </div>
              )}
              {st.result != null && String(st.result).length > 0 && (
                <pre
                  dir="ltr"
                  className="mt-1.5 max-h-44 overflow-auto whitespace-pre-wrap break-words rounded bg-black/50 border border-zinc-900 p-2 text-emerald-300/90 text-[11px]"
                >
                  {String(st.result)}
                </pre>
              )}
            </div>
          ))}
          {m.ts === 'LIVE' && (
            <div className="font-mono text-[11px] text-cyan-400 animate-pulse">
              <span dir="ltr">▍</span> {lang === 'ar' ? 'التنفيذ جارٍ…' : 'executing…'}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function CommandCenter() {
  const cinemaPhase = useJasperStore((s) => s.cinemaPhase);
  const inhale = useJasperStore((s) => s.inhale);
  const voiceState = useJasperStore((s) => s.voiceState);
  const voiceLive = useJasperStore((s) => s.voiceLive);
  const liveLine = useJasperStore((s) => s.liveLine);
  const activeJobs = useJasperStore((s) => s.activeJobs);
  const messages = useJasperStore((s) => s.messages);
  const lang = useJasperStore((s) => s.lang);
  const [input, setInput] = useState('');
  const [terminalOpen, setTerminalOpen] = useState(false);
  const logRef = useRef(null);

  // ── Auto-open the live terminal whenever a job is running ──
  useEffect(() => {
    if (activeJobs.length > 0) setTerminalOpen(true);
  }, [activeJobs.length]);

  // ── Auto-scroll the terminal log to the last line as steps arrive ──
  const stepsTotal = messages.reduce((n, m) => n + (Array.isArray(m.steps) ? m.steps.length : 0), 0);
  useEffect(() => {
    if (terminalOpen && logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [terminalOpen, messages, stepsTotal]);

  if (cinemaPhase === 'sleep' || cinemaPhase === 'prewake') return <DeepSleepScene />;
  if (cinemaPhase === 'rising' || cinemaPhase === 'bloom') return <WakeBloom />;

  const send = async (e) => {
    e?.preventDefault();
    const clean = input.trim();
    if (!clean) return;
    setInput('');
    setTerminalOpen(true); // the moment Youssef sends a command → live terminal opens
    const reply = await useJasperStore.getState().sendChat(clean);
    if (reply) {
      const r = String(reply);
      // Long reports/tables (>160 chars or ## / |) → terminal drawer ONLY.
      // The voice + typewriter get ONLY a clean 1–2 sentence summary.
      if (r.length > 160 || /##|\|/.test(r)) setTerminalOpen(true);
      speakText(speechSummary(r), lang);
    }
  };

  // The holo-bridge (360° ring + telemetry arcs + holo cards) shrinks smoothly
  // while the drawer is open; the page uses min-h (scrollable) so nothing clips.
  const hudSize = terminalOpen ? 'min(42vw, 36vh, 320px)' : 'min(74vw, 62vh, 560px)';

  return (
    <div className={`min-h-[calc(100vh-104px)] flex flex-col items-center gap-4 px-4 py-4 ${terminalOpen ? 'justify-start' : 'justify-center'}`}>
      <SpatialHud size={hudSize}>
        <ArcReactor
          size="100%"
          talking={voiceState === 'speaking' || activeJobs.length > 0}
          inhale={inhale}
        />
      </SpatialHud>

      <TypewriterLine text={liveLine} active={voiceLive} />

      {/* ── Holographic Glass Execution Stream ─────────────────────────── */}
      {terminalOpen && (
        <div className="w-full max-w-3xl">
          <div
            className="rounded-xl overflow-hidden backdrop-blur-xl"
            style={{
              border: '1px solid color-mix(in srgb, var(--jasper-accent) 55%, transparent)',
              background: 'linear-gradient(180deg, rgba(4,8,14,0.82), rgba(2,4,8,0.9))',
              boxShadow: '0 0 34px var(--jasper-glow), inset 0 1px 0 rgba(255,255,255,0.06), inset 0 0 40px rgba(0,0,0,0.4)',
            }}
          >
            {/* glowing top scan-line */}
            <div className="h-[2px] w-full" style={{ background: 'linear-gradient(90deg, transparent, var(--jasper-accent), transparent)', boxShadow: '0 0 12px var(--jasper-glow)' }} />
            <div className="flex items-center gap-2 px-4 py-2.5 border-b" style={{ borderColor: 'color-mix(in srgb, var(--jasper-accent) 22%, transparent)' }}>
              <Terminal className="w-3.5 h-3.5 accent-text" />
              <span className="font-mono text-[11px] accent-text tracking-[0.18em]" dir="ltr" style={{ fontFamily: 'Orbitron, sans-serif' }}>
                HOLOGRAPHIC EXECUTION STREAM
              </span>
              <span className="font-mono text-[10px] text-zinc-500" dir="ltr">jasper@l40s</span>
              <span className={`ms-auto font-mono text-[10px] ${activeJobs.length > 0 ? 'text-emerald-400' : 'text-zinc-500'}`} dir="ltr">
                {activeJobs.length > 0 ? `● ${activeJobs.length} job${activeJobs.length > 1 ? 's' : ''} running` : '○ idle'}
              </span>
              <button
                type="button"
                onClick={() => setTerminalOpen(false)}
                title={lang === 'ar' ? 'طي التيرمينال' : 'Close terminal'}
                className="ms-2 p-1 rounded-md text-zinc-500 hover:text-zinc-100 hover:bg-zinc-800 transition"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
            <div ref={logRef} className="h-64 overflow-y-auto px-4 py-3 space-y-4">
              {messages.map((m, i) => (
                <TerminalMessage key={m.id || i} m={m} lang={lang} />
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-col items-center w-full max-w-xl">
        <VoiceEnrollCapsule />
        <form onSubmit={send} className="w-full">
          <div className="flex items-center gap-2.5 px-4 py-3 rounded-xl border border-zinc-800 bg-black/60 backdrop-blur-md transition focus-within:border-[var(--jasper-accent)]/70 focus-within:shadow-[0_0_18px_var(--jasper-glow)]">
            <Terminal className="w-4 h-4 accent-text shrink-0" />
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={lang === 'ar' ? 'اكتب أمرك…' : 'Type your command…'}
              className="flex-1 bg-transparent outline-none text-sm text-zinc-100 placeholder:text-zinc-600"
              aria-label={lang === 'ar' ? 'سطر الأمر' : 'command line'}
            />
            <button
              type="button"
              onClick={() => setTerminalOpen((v) => !v)}
              title={lang === 'ar' ? (terminalOpen ? 'طي شاشة التيرمينال' : 'فتح شاشة التيرمينال الحي') : terminalOpen ? 'Close live terminal' : 'Open live terminal'}
              aria-label={lang === 'ar' ? 'شاشة التيرمينال' : 'live terminal'}
              className={`p-1.5 rounded-lg border transition ${
                terminalOpen
                  ? 'border-[var(--jasper-accent)] accent-text bg-[var(--jasper-accent)]/15 shadow-[0_0_12px_var(--jasper-glow)]'
                  : 'border-zinc-700 text-zinc-400 hover:text-zinc-100 hover:border-zinc-500'
              }`}
            >
              <span className="block font-mono text-xs font-bold leading-none" dir="ltr">&gt;_</span>
            </button>
            <button
              type="submit"
              title={lang === 'ar' ? 'إرسال' : 'Send'}
              className="p-1.5 rounded-lg border border-[var(--jasper-accent)]/50 accent-text hover:bg-[var(--jasper-accent)]/15 transition"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
