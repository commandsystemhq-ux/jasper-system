import { useRef, useEffect, useState } from 'react';
import { Terminal, X, Send, Fingerprint, Image as ImageIcon } from 'lucide-react';
import ArcReactor from '../components/jasper/ArcReactor';
// OrbitalModules intentionally NOT rendered — Pure Void Spatial HUD restored.
import LiveFeed from '../components/jasper/LiveFeed';
import SystemAudio from '../components/jasper/SystemAudio';
import { SpatialHud } from '../components/jasper/SpatialHud';
import { DeepSleepScene, WakeBloom, TypewriterLine, ErrorBoundary } from '../components/ui';
import { tryLocalNavigationCommand } from '../lib/voiceNav';
import { useJasperStore } from '../stores/useJasperStore';
import { speakText, speechSummary, recordCleanPcmWav, blobToB64 } from '../hooks/useVoice';
import { useNavigate } from 'react-router-dom';

/**
 * BiometricsCapsule — Youssef's REAL biometric identity (100% local, no cloud).
 *  • Voiceprint: recordCleanPcmWav(4) → clean 16kHz PCM WAV → POST /api/voice/enroll
 *  • Faceprint:  4 hidden webcam JPEG frames → POST /api/face/enroll (optional)
 *  • Biometric Lock ON/OFF → POST /api/voice/lock (via store.toggleVoiceLock)
 *  • Gaze Cam ON/OFF → toggles visionActive (the gaze-awareness engine)
 */
function BiometricsCapsule() {
  const {
    lang, addToast, apiUrl, apiKey,
    voiceLockBypass, toggleVoiceLock,
    faceEnrolled, setFaceEnrolled,
    visionActive, setVisionActive,
  } = useJasperStore();
  const [recording, setRecording] = useState(false);
  const [faceBusy, setFaceBusy] = useState(false);

  const enrollVoice = async () => {
    if (recording || !apiUrl) return;
    try {
      setRecording(true);
      addToast('info', lang === 'ar' ? 'تحدث بشكل طبيعي لمدة 4 ثوانٍ لتسجيل بصمتك الصوتية…' : 'Speak naturally for 4 seconds to register your voice...');
      const blob = await recordCleanPcmWav({ seconds: 4 });
      const b64 = await blobToB64(blob);
      const res = await fetch(`${apiUrl}/api/voice/enroll`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ audio_b64: b64, note: 'Youssef enrollment' }),
      });
      const d = await res.json().catch(() => ({}));
      if (d.enrolled) addToast('success', lang === 'ar' ? 'تم تحديث البصمة الصوتية! جاسبر يتعلم صوتك باستمرار.' : 'Voiceprint updated! JASPER now learns your voice continuously.');
      else addToast('warning', lang === 'ar' ? 'عينة الصوت خافتة جدًا، حاول مرة أخرى.' : 'Voice sample too quiet, please retry.');
    } catch {
      addToast('error', lang === 'ar' ? 'تم رفض الوصول للميكروفون.' : 'Microphone access denied.');
    } finally {
      setRecording(false);
    }
  };

  const enrollFace = async () => {
    if (faceBusy || !apiUrl) return;
    let stream = null;
    try {
      setFaceBusy(true);
      addToast('info', lang === 'ar' ? 'انظر إلى الكاميرا… 4 لقطات سريعة' : 'Look at the camera… 4 quick frames');
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240, facingMode: 'user' } });
      const vid = document.createElement('video');
      vid.muted = true;
      vid.playsInline = true;
      vid.srcObject = stream;
      await vid.play();
      const canvas = document.createElement('canvas');
      canvas.width = 320; canvas.height = 240;
      const ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('no 2d context');
      const frames: string[] = [];
      for (let i = 0; i < 4; i += 1) {
        await new Promise((r) => setTimeout(r, 350));
        try {
          ctx.drawImage(vid, 0, 0, 320, 240);
          frames.push(canvas.toDataURL('image/jpeg', 0.7).split(',')[1]);
        } catch {}
      }
      if (!frames.length) throw new Error('no frames captured');
      const res = await fetch(`${apiUrl}/api/face/enroll`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ frames_b64: frames }),
      });
      const d = await res.json().catch(() => ({}));
      if (d.ok) {
        setFaceEnrolled(true);
        addToast('success', lang === 'ar' ? 'تم تسجيل بصمة الوجه! الكاميرا ستعرفك فورًا.' : 'Faceprint enrolled! The camera now recognises you.');
      } else {
        addToast('warning', lang === 'ar' ? 'تعذّر التعرف على الوجه بوضوح، حاول مرة أخرى.' : 'Face not recognised clearly, please retry.');
      }
    } catch {
      addToast('error', lang === 'ar' ? 'تم رفض الوصول للكاميرا.' : 'Camera access denied.');
    } finally {
      if (stream) stream.getTracks().forEach((t) => t.stop());
      setFaceBusy(false);
    }
  };

  const lockOn = !voiceLockBypass;
  const pillBase = 'flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-[11px] font-mono transition-all';

  return (
    <div className="flex flex-wrap items-center justify-center gap-2 mt-3">
      <button
        type="button"
        onClick={enrollVoice}
        disabled={recording}
        className={`${pillBase} border-cyan-500/40 bg-cyan-950/30 text-cyan-300 hover:bg-cyan-500/20 shadow-[0_0_15px_rgba(0,217,255,0.2)] disabled:opacity-50`}
      >
        <Fingerprint className="w-3.5 h-3.5 text-cyan-400" />
        <span>{recording ? (lang === 'ar' ? 'أستمع (4ث)…' : 'Listening (4s)...') : (lang === 'ar' ? 'تحديث البصمة الصوتية ✦' : 'Update Voiceprint ✦')}</span>
      </button>
      <button
        type="button"
        onClick={enrollFace}
        disabled={faceBusy}
        className={`${pillBase} border-emerald-500/40 bg-emerald-950/30 text-emerald-300 hover:bg-emerald-500/20 shadow-[0_0_15px_rgba(16,185,129,0.2)] disabled:opacity-50`}
      >
        <ImageIcon className="w-3.5 h-3.5 text-emerald-400" />
        <span>{faceBusy ? (lang === 'ar' ? 'التقاط اللقطات…' : 'Capturing…') : (lang === 'ar' ? 'تسجيل بصمة الوجه ✦' : 'Enroll Faceprint ✦')}</span>
      </button>
      <button
        type="button"
        onClick={() => toggleVoiceLock()}
        title={lang === 'ar' ? 'قفل البصمة: يسمع جاسبر صوتك أنت فقط' : 'Biometric Lock: JASPER hears YOUR voice only'}
        className={`${pillBase} ${lockOn ? 'border-amber-500/50 bg-amber-950/30 text-amber-300 shadow-[0_0_15px_rgba(245,158,11,0.25)]' : 'border-zinc-700 bg-zinc-900/40 text-zinc-400 hover:text-zinc-200'}`}
      >
        <span className={`w-1.5 h-1.5 rounded-full ${lockOn ? 'bg-amber-400 animate-pulse' : 'bg-zinc-600'}`} />
        <span>{lang === 'ar' ? 'قفل البصمة' : 'Biometric Lock'}: {lockOn ? 'ON' : 'OFF'}</span>
      </button>
      <button
        type="button"
        onClick={() => setVisionActive(!visionActive)}
        title={lang === 'ar' ? 'كاميرا النظرة: الاستجابة الفورية عند النظر للشاشة' : 'Gaze Cam: instant response when you face the screen'}
        className={`${pillBase} ${visionActive ? 'border-violet-500/50 bg-violet-950/30 text-violet-300 shadow-[0_0_15px_rgba(139,92,246,0.25)]' : 'border-zinc-700 bg-zinc-900/40 text-zinc-400 hover:text-zinc-200'}`}
      >
        <span className={`w-1.5 h-1.5 rounded-full ${visionActive ? 'bg-violet-400 animate-pulse' : 'bg-zinc-600'}`} />
        <span>{lang === 'ar' ? 'كاميرا النظرة' : 'Gaze Cam'}: {visionActive ? 'ON' : 'OFF'}</span>
      </button>
      {faceEnrolled && (
        <span className="text-[9px] font-mono text-emerald-500/70 uppercase tracking-widest" dir="ltr">
          ● faceprint enrolled
        </span>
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
function TerminalMessage({ m, lang }: { m: import('../stores/useJasperStore').Message; lang: string }) {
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
          {steps.map((st: import('../stores/useJasperStore').StepInfo, si: number) => (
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

/**
 * SchematicCard — a glowing holographic technical blueprint for a subject.
 * A clean SVG "schematic" (grid + concentric geometry + callout lines) so the
 * card always reads as a real engineering drawing, not a blank box.
 */
function SchematicCard({ subject, lang }: { subject: string; lang: string }) {
  const ar = lang === 'ar';
  return (
    <div
      className="rounded-xl overflow-hidden backdrop-blur-xl"
      style={{
        border: '1px solid color-mix(in srgb, var(--jasper-accent) 55%, transparent)',
        background: 'linear-gradient(180deg, rgba(4,8,14,0.82), rgba(2,4,8,0.9))',
        boxShadow: '0 0 34px var(--jasper-glow), inset 0 1px 0 rgba(255,255,255,0.06), inset 0 0 40px rgba(0,0,0,0.4)',
      }}
    >
      <div className="h-[2px] w-full" style={{ background: 'linear-gradient(90deg, transparent, var(--jasper-accent), transparent)', boxShadow: '0 0 12px var(--jasper-glow)' }} />
      <div className="flex items-center gap-2 px-4 py-2.5 border-b" style={{ borderColor: 'color-mix(in srgb, var(--jasper-accent) 22%, transparent)' }}>
        <ImageIcon className="w-3.5 h-3.5 accent-text" />
        <span className="font-mono text-[11px] accent-text tracking-[0.18em]" dir="ltr" style={{ fontFamily: 'Orbitron, sans-serif' }}>
          HOLOGRAPHIC SCHEMATIC
        </span>
        <span className="font-mono text-[10px] text-zinc-500" dir="ltr">{subject}</span>
        <span className="ms-auto font-mono text-[10px] text-emerald-400" dir="ltr">● LIVE</span>
        <button
          type="button"
          onClick={() => useJasperStore.getState().hideDiagram()}
          title={ar ? 'طي المخطط' : 'Close schematic'}
          className="ms-2 p-1 rounded-md text-zinc-500 hover:text-zinc-100 hover:bg-zinc-800 transition"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
      <div className="p-4">
        <div className="flex items-center gap-3 mb-3">
          <span className="text-2xl accent-text" style={{ textShadow: '0 0 12px var(--jasper-glow)' }}>◈</span>
          <div className="min-w-0">
            <h3 className="font-bold accent-text tracking-wide text-sm truncate" style={{ fontFamily: 'Orbitron, Cairo, sans-serif' }}>
              {subject}
            </h3>
            <span className="text-[9px] text-zinc-500 uppercase tracking-[0.25em]">
              {ar ? 'مخطط تقني هولوجرامي' : 'Technical blueprint · projected'}
            </span>
          </div>
        </div>
        {/* Stylised engineering schematic (pure SVG, always renders) */}
        <svg viewBox="0 0 320 150" className="w-full h-36" style={{ direction: 'ltr' }} aria-hidden="true">
          <defs>
            <pattern id="schem-grid" width="20" height="20" patternUnits="userSpaceOnUse">
              <path d="M20 0H0V20" fill="none" stroke="rgba(0,217,255,0.12)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect x="0" y="0" width="320" height="150" fill="url(#schem-grid)" />
          <g stroke="var(--jasper-accent)" fill="none" strokeWidth="1.2" opacity="0.9">
            <circle cx="160" cy="75" r="46" />
            <circle cx="160" cy="75" r="30" strokeDasharray="4 6" />
            <circle cx="160" cy="75" r="12" />
            <line x1="160" y1="12" x2="160" y2="138" opacity="0.5" />
            <line x1="96" y1="75" x2="224" y2="75" opacity="0.5" />
            <path d="M160 29 L206 75 L160 121 L114 75 Z" opacity="0.7" />
          </g>
          <g fill="var(--jasper-accent)" fontSize="8" fontFamily="monospace" opacity="0.85">
            <text x="212" y="40">Ø 92</text>
            <text x="212" y="118">Ø 60</text>
            <text x="24" y="30">SEC-A/A</text>
          </g>
          <g stroke="var(--jasper-accent)" strokeWidth="0.8" opacity="0.6">
            <line x1="206" y1="38" x2="196" y2="46" />
            <line x1="206" y1="116" x2="196" y2="108" />
          </g>
        </svg>
        <p className="mt-3 text-[11px] text-zinc-400 leading-relaxed font-mono" dir="ltr">
          {ar
            ? `تم إسقاط المخطط التقني لـ «${subject}» على الشبكة الهولوجرامية. قل "Dismiss" للعودة إلى المفاعل النقي.`
            : `Technical blueprint for “${subject}” projected onto the holographic grid. Say “Dismiss” to return to the pure reactor.`}
        </p>
      </div>
    </div>
  );
}

/**
 * CommandCenter — the PURE VOID.
 *
 *  • The ONLY thing on screen is the Arc Reactor heart + its 360° audio
 *    spectrum ring + a faint live listening indicator.
 *  • No fixed chat box, no auto-shown terminal, no recording capsule.
 *  • EVERYTHING else emanates radially from the core, by voice:
 *      - "Show terminal" / "Where is the build" → the Holographic Glass
 *        Terminal drawer blooms out of the heart.
 *      - "Show illustration/diagram of X" → a glowing technical schematic.
 *      - "Close terminal" / "Dismiss" → it vanishes, back to the pure void.
 *  • Hand-typing is a hidden floating capsule: Ctrl+K or click the reactor.
 */
export default function CommandCenter() {
  const cinemaPhase = useJasperStore((s) => s.cinemaPhase);
  const inhale = useJasperStore((s) => s.inhale);
  const voiceState = useJasperStore((s) => s.voiceState);
  const voiceLive = useJasperStore((s) => s.voiceLive);
  const liveLine = useJasperStore((s) => s.liveLine);
  const activeJobs = useJasperStore((s) => s.activeJobs);
  const messages = useJasperStore((s) => s.messages);
  const lang = useJasperStore((s) => s.lang);
  const terminalVisible = useJasperStore((s) => s.terminalVisible);
  const diagramSubject = useJasperStore((s) => s.diagramSubject);
  const navigate = useNavigate();
  const [input, setInput] = useState('');
  const [capsuleOpen, setCapsuleOpen] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);

  const stepsTotal = messages.reduce((n, m) => n + (Array.isArray(m.steps) ? m.steps.length : 0), 0);
  useEffect(() => {
    if (terminalVisible && logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [terminalVisible, messages, stepsTotal]);

  if (cinemaPhase === 'sleep' || cinemaPhase === 'prewake') return <DeepSleepScene />;
  if (cinemaPhase === 'rising' || cinemaPhase === 'bloom') return <WakeBloom />;

  const panelOpen = terminalVisible || !!diagramSubject || capsuleOpen;
  const hudSize = panelOpen ? 'min(52vw, 40vh, 380px)' : 'min(74vw, 62vh, 560px)';
  // isAwake intentionally unused here — Pure Void HUD uses cinemaPhase for visibility.

  const send = async (e: React.FormEvent) => {
    e?.preventDefault();
    const clean = input.trim();
    if (!clean) return;
    setInput('');
    // Gate 2.7: the issued command itself joins the Live Feed instantly…
    useJasperStore.getState().pushFeedItem('chat', clean.slice(0, 90));

    // ── Voice-driven module navigation (instant, no LLM round-trip) ──────────
    const nav = tryLocalNavigationCommand(clean);
    if (nav) {
      if (nav.isClose) {
        navigate('/');
        useJasperStore.getState().closeTerminal();
        speakText(nav.confirmation, lang);
        return;
      }
      if (nav.isTerminal) {
        useJasperStore.getState().openTerminal();
        speakText(nav.confirmation, lang);
        return;
      }
      if (nav.path) {
        navigate(nav.path);
        speakText(nav.confirmation, lang);
        return;
      }
    }

    // …and the J.A.R.V.I.S. reply is pushed inside sendChat (store).
    const reply = await useJasperStore.getState().sendChat(clean);
    if (reply) {
      // The terminal ONLY opens on an explicit request
      // ("Show terminal" / "Where is the build") — never automatically.
      speakText(speechSummary(String(reply)), lang);
    }
  };

  return (
    <div className={`relative min-h-[calc(100vh-104px)] flex flex-col items-center px-4 py-4 ${panelOpen ? 'justify-start pt-6' : 'justify-center'}`}>
      {/* Gate 2.3: system audio identity — boot chord + idle ambient hum */}
      <SystemAudio />
      {/* Gate 2.6: holographic live activity overlay (max 5, auto-dismiss) */}
      <LiveFeed />
      <div className="relative flex flex-col items-center">
      {/* ── THE ARC REACTOR — the only thing on a pure void screen ── */}
      <button
        type="button"
        onClick={() => setCapsuleOpen((v) => !v)}
        className="relative rounded-full focus:outline-none group"
        title={lang === 'ar' ? 'انقر لتظهر كبسولة الكتابة' : 'Click to reveal the typing capsule'}
        aria-label={lang === 'ar' ? 'قلب المفاعل' : 'Arc Reactor core'}
      >
        <SpatialHud size={hudSize}>
          <ArcReactor
            size="100%"
            talking={voiceState === 'speaking'}
            inhale={inhale}
            voiceState={voiceState}
          />
        </SpatialHud>
      </button>

      {/* Orbital ring removed — Pure Void Spatial HUD restored (voice-driven nav). */}
      </div>

      {/* Faint live listening indicator (the quiet "hearing" pulse) */}
      <div className="mt-3 flex items-center gap-2 opacity-70">
        <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" />
        <span className="text-[10px] uppercase tracking-[0.35em] text-zinc-500 font-mono">
          {voiceState === 'speaking' ? (lang === 'ar' ? 'جاسبر يتحدث' : 'SPEAKING')
            : voiceState === 'thinking' ? (lang === 'ar' ? 'يفكّر' : 'THINKING')
            : (lang === 'ar' ? 'يستمع' : 'LISTENING')}
        </span>
      </div>

      <ErrorBoundary fallback={null}><TypewriterLine text={liveLine} active={voiceLive} /></ErrorBoundary>

      {/* ── Holographic Glass Terminal — emanates from the core (voice: "Show terminal") ── */}
      {terminalVisible && (
        <div className="core-emanate w-full max-w-3xl mt-4">
          <div
            className="rounded-xl overflow-hidden backdrop-blur-xl"
            style={{
              border: '1px solid color-mix(in srgb, var(--jasper-accent) 55%, transparent)',
              background: 'linear-gradient(180deg, rgba(4,8,14,0.82), rgba(2,4,8,0.9))',
              boxShadow: '0 0 34px var(--jasper-glow), inset 0 1px 0 rgba(255,255,255,0.06), inset 0 0 40px rgba(0,0,0,0.4)',
            }}
          >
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
                onClick={() => useJasperStore.getState().closeTerminal()}
                title={lang === 'ar' ? 'طي التيرمينال' : 'Close terminal'}
                className="ms-2 p-1 rounded-md text-zinc-500 hover:text-zinc-100 hover:bg-zinc-800 transition"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
            <div ref={logRef} className="h-64 overflow-y-auto px-4 py-3 space-y-4">
              {messages.map((m: import('../stores/useJasperStore').Message, i: number) => (
                <TerminalMessage key={m.id || i} m={m} lang={lang} />
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ── Holographic schematic — emanates from the core (voice: "Show illustration/diagram of X") ── */}
      {diagramSubject && (
        <div className="core-emanate w-full max-w-2xl mt-4">
          <SchematicCard subject={diagramSubject} lang={lang} />
        </div>
      )}

      {/* ── Hidden typing capsule — Ctrl+K or click the reactor ── */}
      {capsuleOpen && (
        <div className="core-emanate w-full max-w-xl mt-4">
          <div className="flex items-center gap-2 mb-2 px-1">
            <Fingerprint className="w-3.5 h-3.5 accent-text" />
            <span className="text-[10px] uppercase tracking-[0.25em] text-zinc-500">
              {lang === 'ar' ? 'كبسولة الكتابة' : 'Typing capsule'}
            </span>
            <button
              type="button"
              onClick={() => (terminalVisible ? useJasperStore.getState().closeTerminal() : useJasperStore.getState().openTerminal())}
              title={terminalVisible ? (lang === 'ar' ? 'إخفاء البث الحي للتنفيذ' : 'Hide live execution stream') : (lang === 'ar' ? 'عرض البث الحي للتنفيذ' : 'Show live execution stream')}
              aria-label={terminalVisible ? 'Hide terminal' : 'Show terminal'}
              className={`ms-auto p-1.5 rounded-md border transition ${terminalVisible
                ? 'border-[var(--jasper-accent)]/60 accent-text bg-[var(--jasper-accent)]/10 shadow-[0_0_12px_var(--jasper-glow)]'
                : 'border-zinc-700/70 text-zinc-500 hover:text-zinc-200 hover:border-zinc-500'}`}
            >
              <Terminal className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setCapsuleOpen(false)}
              className="text-[10px] text-zinc-500 hover:text-zinc-200 transition"
            >
              {lang === 'ar' ? 'إخفاء' : 'hide'}
            </button>
          </div>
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
                type="submit"
                title={lang === 'ar' ? 'إرسال' : 'Send'}
                className="p-1.5 rounded-lg border border-[var(--jasper-accent)]/50 accent-text hover:bg-[var(--jasper-accent)]/15 transition"
              >
                <Send className="w-4 h-4" />
              </button>
            </div>
          </form>

          {/* ── Biometrics: voiceprint + faceprint + lock/gaze toggles ── */}
          <BiometricsCapsule />
        </div>
      )}
    </div>
  );
}
