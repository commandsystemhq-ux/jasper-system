import React, { Component, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Search, CheckCircle2, AlertTriangle, Info, X, Sparkles, Sun, Moon, Hand, Cpu, Zap, Activity } from 'lucide-react';
import { useJasperStore } from '../stores/useJasperStore.js';
import { speakText, playHudTone, runMorningBriefing, speakReact } from '../hooks/useVoice.js';
import ArcReactor from './ArcReactor.jsx';

export class ErrorBoundary extends Component {
  constructor(p) { super(p); this.state = { err: null }; }
  static getDerivedStateFromError(err) { return { err }; }
  render() {
    if (this.state.err) return this.props.fallback !== undefined ? this.props.fallback : (<div className="min-h-screen bg-[#0a0a0a] text-red-400 flex flex-col items-center justify-center p-6 text-center"><AlertTriangle className="w-12 h-12 mb-3" /><h2 className="text-xl font-bold mb-2">System Recovery Mode</h2><p className="text-sm text-zinc-400 mb-4">{String(this.state.err?.message || 'UI Error')}</p><button onClick={() => window.location.reload()} className="px-4 py-2 border border-red-500/60 bg-red-500/10 rounded text-sm">Retry</button></div>);
    return this.props.children;
  }
}

export function LoadingSpinner({ label = 'INITIALIZING...' }) {
  return (<div className="flex flex-col items-center justify-center py-20 gap-3"><div className="w-12 h-12 rounded-full border-2 border-[var(--jasper-accent)] border-t-transparent animate-spin" /><span className="text-xs tracking-widest uppercase accent-text">{label}</span></div>);
}

export function ToastContainer() {
  const toasts = useJasperStore((s) => s.toasts);
  const icons = { success: CheckCircle2, error: AlertTriangle, warning: AlertTriangle, info: Info };
  const colors = { success: 'border-emerald-400/60 text-emerald-300', error: 'border-rose-500/60 text-rose-300', warning: 'border-amber-400/60 text-amber-300', info: 'border-cyan-400/60 text-cyan-200' };
  return (
    <div className="fixed bottom-4 left-4 z-50 flex flex-col gap-2 max-w-xs pointer-events-none">
      <AnimatePresence>
        {toasts.map((t) => { const Icon = icons[t.type] || Info; return (
          <motion.div key={t.id} initial={{ opacity: 0, x: -30 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -30 }} className={`pointer-events-auto flex items-center gap-2 px-3 py-2 bg-black/90 border backdrop-blur-md rounded text-xs ${colors[t.type] || colors.info}`}>
            <Icon className="w-4 h-4 shrink-0" /><span>{t.text}</span>
          </motion.div>); })}
      </AnimatePresence>
    </div>
  );
}

export function MomentOverlay() {
  const moment = useJasperStore((s) => s.moment);
  const lang = useJasperStore((s) => s.lang);
  useEffect(() => {
    if (!moment) return;
    // Zero hardcoded replies: improvise the line live (canned fallback only if server down)
    if (moment.type === 'success') { playHudTone('wake'); speakReact('moment_success', moment.text || 'Well done, Youssef.', 'en'); }
    else { playHudTone('error'); speakReact('moment_error', moment.text || 'Something went wrong, Youssef.', 'en'); }
  }, [moment]);
  return (
    <AnimatePresence>
      {moment && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className={`fixed inset-0 z-50 pointer-events-none flex items-center justify-center ${moment.type === 'error' ? 'bg-rose-600/20' : 'bg-cyan-500/10'}`}>
          <motion.div initial={{ scale: 0.8 }} animate={{ scale: 1 }} exit={{ scale: 0.8 }} className={`px-8 py-5 border-2 bg-black/90 rounded-lg text-center backdrop-blur-xl ${moment.type === 'error' ? 'border-rose-500 text-rose-300' : 'border-emerald-400 text-emerald-300'}`}>
            <Sparkles className="w-8 h-8 mx-auto mb-2" /><div className="text-lg font-bold tracking-wide">{moment.text}</div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function RoutineModal() {
  const { routineModal, setRoutineModal, lang, setAwake, addSharedMemory } = useJasperStore();
  const [doneText, setDoneText] = useState('');
  const [briefing, setBriefing] = useState(null);

  // Morning: pull the smart briefing (L40S temp/VRAM + last commit + last training)
  useEffect(() => {
    if (routineModal !== 'morning') return undefined;
    let cancelled = false;
    runMorningBriefing({ speak: true }).then((lines) => { if (!cancelled && lines) setBriefing(lines); });
    return () => { cancelled = true; };
  }, [routineModal]);

  if (!routineModal) return null;
  const isMorning = routineModal === 'morning';
  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4">
      <motion.div initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} className="w-full max-w-md border border-[var(--jasper-accent)] bg-zinc-950/95 p-6 rounded-xl hud-glow">
        <div className="flex justify-between items-center mb-4">
          <div className="flex items-center gap-2 accent-text font-bold">{isMorning ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}<span>{isMorning ? (lang === 'ar' ? 'الطقس الصباحي' : 'Morning Sequence') : (lang === 'ar' ? 'طقس المساء' : 'Evening Review')}</span></div>
          <button onClick={() => setRoutineModal(null)} className="text-zinc-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>
        {isMorning ? (
          <div className="space-y-3 text-sm text-zinc-300">
            <p className="accent-text font-semibold">{lang === 'ar' ? 'صباح النور يا يوسف! كيف كان نومك؟' : 'Good morning, sir. All 12 modules and L40S core are online.'}</p>
            {briefing ? (
              <div className="p-3 rounded bg-black/60 border border-zinc-800 text-xs space-y-1.5">
                {briefing.map((line, i) => (<p key={i} className="leading-relaxed">{line}</p>))}
              </div>
            ) : (
              <div className="p-3 rounded bg-black/60 border border-zinc-800 text-xs space-y-1"><div>• GPU: NVIDIA L40S (46 GB VRAM) Ready</div><div>• Brain: jasper-brain (0.35s latency)</div><div>• Self-Training: QLoRA Pipeline Armed</div></div>
            )}
            <button onClick={() => { setAwake(true); setRoutineModal(null); }} className="w-full py-2 rounded bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text font-semibold">{lang === 'ar' ? 'ابدأ اليوم بكامل القوة' : 'Engage Full Systems'}</button>
          </div>
        ) : (
          <div className="space-y-3 text-sm text-zinc-300">
            <p>{lang === 'ar' ? 'إيه أهم إنجاز خلصته النهاردة عشان نحفظه في الذاكرة؟' : 'What did you accomplish today?'}</p>
            <input value={doneText} onChange={(e) => setDoneText(e.target.value)} placeholder={lang === 'ar' ? 'اكتب ملخص اليوم...' : 'Today achievement...'} className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-xs text-white" />
            <button onClick={() => { if (doneText.trim()) addSharedMemory(doneText.trim(), 'evening'); setDoneText(''); setAwake(false); setRoutineModal(null); }} className="w-full py-2 rounded bg-purple-500/20 border border-purple-400 text-purple-200 font-semibold">{lang === 'ar' ? 'حفظ والدخول في وضع السكون' : 'Archive & Sleep'}</button>
          </div>
        )}
      </motion.div>
    </div>
  );
}

export function CommandPalette() {
  const { paletteOpen, setPaletteOpen, lang, setMood, setRoutineModal, toggleLang, setActiveOverlay } = useJasperStore();
  const [q, setQ] = useState('');
  const navigate = useNavigate();
  const overlayCommands = [
    { id: 'workshop', label: lang === 'ar' ? 'ورشة الهولوغرام' : 'Hologram Workshop' },
    { id: 'memory', label: lang === 'ar' ? 'خزنة الذاكرة' : 'Memory Vault' },
    { id: 'security', label: lang === 'ar' ? 'مصفوفة الأمان' : 'Security Matrix' },
    { id: 'training', label: lang === 'ar' ? 'التدريب الذاتي' : 'Training Lab' },
    { id: 'swarm', label: lang === 'ar' ? 'تحكم السرب' : 'Swarm Control' },
    { id: 'engineering', label: lang === 'ar' ? 'مختبر الهندسة' : 'Engineering Lab' },
    { id: 'night-shift', label: lang === 'ar' ? 'الوردية الليلية' : 'Night Shift' },
    { id: 'voice', label: lang === 'ar' ? 'محرك الصوت' : 'Voice Engine' },
    { id: 'skills', label: lang === 'ar' ? 'ساحة المهارات' : 'Skill Forge' },
    { id: 'analytics', label: lang === 'ar' ? 'التحليلات' : 'Analytics' },
    { id: 'logs', label: lang === 'ar' ? 'سجلات النظام' : 'System Logs' },
    { id: 'iphone', label: lang === 'ar' ? 'جسر الآيفون' : 'iPhone Bridge' },
    { id: 'settings', label: lang === 'ar' ? 'الإعدادات' : 'Settings' },
    { id: 'about', label: lang === 'ar' ? 'حول' : 'About' },
  ];
  const actions = useMemo(() => [
    { id: 'home', label: lang === 'ar' ? 'مركز القيادة' : 'Command Center', run: () => navigate('/') },
    ...overlayCommands.map((m) => ({ id: m.id, label: m.label, run: () => setActiveOverlay(m.id) })),
    { id: 'morning', label: lang === 'ar' ? 'تشغيل الطقس الصباحي' : 'Morning Routine', run: () => setRoutineModal('morning') },
    { id: 'evening', label: lang === 'ar' ? 'تشغيل طقس المساء' : 'Evening Review', run: () => setRoutineModal('evening') },
    { id: 'lang', label: lang === 'ar' ? 'تبديل اللغة EN/AR' : 'Switch AR/EN', run: () => toggleLang() },
    { id: 'm_friend', label: lang === 'ar' ? 'مزاج: صديق' : 'Mood: Friend', run: () => setMood('friend') },
    { id: 'm_serious', label: lang === 'ar' ? 'مزاج: جاد' : 'Mood: Serious', run: () => setMood('serious') },
  ], [lang]);
  const filtered = actions.filter((a) => a.label.toLowerCase().includes(q.toLowerCase()));
  if (!paletteOpen) return null;
  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-start justify-center pt-24 p-4" onClick={() => setPaletteOpen(false)}>
      <div className="w-full max-w-lg bg-zinc-950 border border-[var(--jasper-accent)] rounded-xl overflow-hidden hud-glow" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 px-4 py-3 border-b border-zinc-800"><Search className="w-4 h-4 accent-text" /><input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={lang === 'ar' ? 'ابحث عن صفحة أو أمر...' : 'Search...'} className="w-full bg-transparent text-sm text-white outline-none" /><button onClick={() => setPaletteOpen(false)} className="text-zinc-500 hover:text-white"><X className="w-4 h-4" /></button></div>
        <div className="max-h-72 overflow-y-auto divide-y divide-zinc-900">
          {filtered.map((a) => (<button key={a.id} onClick={() => { a.run(); setPaletteOpen(false); setQ(''); }} className="w-full text-start px-4 py-2.5 text-sm text-zinc-200 hover:bg-[var(--jasper-accent)]/15">{a.label}</button>))}
        </div>
      </div>
    </div>
  );
}

export function GestureOverlay({ landmarks, label }) {
  const enabled = useJasperStore((s) => s.gestureEnabled);
  if (!enabled) return null;
  return (
    <div className="fixed bottom-4 right-4 z-40 w-44 h-36 bg-black/85 border border-[var(--jasper-accent)] rounded-lg p-2 backdrop-blur-md">
      <div className="flex items-center justify-between text-[10px] accent-text mb-1"><span className="flex items-center gap-1"><Hand className="w-3 h-3" /> HAND HUD</span><span>{label || 'INIT'}</span></div>
      <svg viewBox="0 0 1 1" className="w-full h-24 bg-zinc-950/80 rounded border border-zinc-800">
        {landmarks ? landmarks.map((pt, i) => (<circle key={i} cx={1 - pt.x} cy={pt.y} r="0.024" fill="var(--jasper-accent)" />)) : (<text x="0.5" y="0.55" textAnchor="middle" fill="#71717a" fontSize="0.09">No Hand</text>)}
      </svg>
    </div>
  );
}

/**
 * JarvisWakeSequence — Cinematic boot animation.
 * Arc Reactor ignites → systems check → "I'm ready, sir."
 */
export function JarvisWakeSequence({ show, onDone }) {
  const lang = useJasperStore((s) => s.lang);
  const [phase, setPhase] = useState(0);
  const [briefing, setBriefing] = useState(null);

  useEffect(() => {
    if (!show) { setPhase(0); setBriefing(null); return undefined; }
    playHudTone('wake');
    // Smart wake-up briefing: speak + display 2 Egyptian lines (L40S + git + training)
    runMorningBriefing({ speak: true }).then((lines) => { if (lines) setBriefing(lines); });
    const t1 = setTimeout(() => setPhase(1), 800);
    const t2 = setTimeout(() => setPhase(2), 2000);
    const t3 = setTimeout(() => setPhase(3), 3200);
    return () => { clearTimeout(t1); clearTimeout(t2); clearTimeout(t3); };
  }, [show]);

  if (!show) return null;

  const steps = [
    { icon: Cpu, text: lang === 'ar' ? 'تفعيل النواة...' : 'Core Ignition...' },
    { icon: Zap, text: lang === 'ar' ? 'ربط L40S GPU...' : 'Linking L40S GPU...' },
    { icon: Activity, text: lang === 'ar' ? 'كل الأنظمة جاهزة' : 'All Systems Online' },
  ];

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 z-[10000] bg-black flex flex-col items-center justify-center"
      onClick={onDone}
    >
      {/* Arc Reactor — the star of the show */}
      <motion.div
        initial={{ scale: 0, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ duration: 1.2, ease: [0.16, 1, 0.3, 1] }}
      >
        <ArcReactor size={200} talking={phase >= 2} />
      </motion.div>

      {/* Status lines */}
      <div className="mt-8 space-y-2 w-64">
        {steps.map((s, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, x: -20 }}
            animate={phase > i ? { opacity: 1, x: 0 } : {}}
            transition={{ delay: i * 0.3 }}
            className="flex items-center gap-2 text-xs"
          >
            <s.icon className={`w-4 h-4 ${phase > i ? 'text-emerald-400' : 'text-zinc-600'}`} />
            <span className={phase > i ? 'text-emerald-300' : 'text-zinc-500'}>{s.text}</span>
            {phase > i && <CheckCircle2 className="w-3 h-3 text-emerald-400" />}
          </motion.div>
        ))}
      </div>

      {/* Final message */}
      {phase >= 3 && (
        <motion.p
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="mt-6 text-sm accent-text tracking-widest"
        >
          {lang === 'ar' ? 'أهلاً يا يوسف. أنا جاهز.' : "Welcome back, sir. I'm ready."}
        </motion.p>
      )}

      {/* Smart briefing: 2 clear Egyptian lines (L40S + last commit + last training) */}
      {phase >= 3 && briefing && (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4 }}
          className="mt-4 space-y-1.5 w-80 max-w-[85vw] text-center"
        >
          {briefing.map((line, i) => (
            <p key={i} className="text-xs text-zinc-300 leading-relaxed">{line}</p>
          ))}
        </motion.div>
      )}

      {/* Click to dismiss hint */}
      <motion.p
        initial={{ opacity: 0 }}
        animate={{ opacity: 0.5 }}
        transition={{ delay: 3.5 }}
        className="absolute bottom-8 text-[10px] text-zinc-600 tracking-wider"
      >
        {lang === 'ar' ? 'اضغط للمتابعة' : 'Click to continue'}
      </motion.p>
    </motion.div>
  );
}

/**
 * DeepSleepScene — "The Deep Sleep" (cinemaPhase: sleep | prewake).
 *
 *  • sleep   : the screen is pitch black, ZERO elements — only a tiny blue dot
 *              at the bottom edge, breathing very slowly (4s cycle).
 *  • prewake : a clap was caught → the dot flashes and a precise vertical beam
 *              shoots up the whole screen as a readiness signal.
 *
 *  The dot is also clickable (a manual "clap") so the sequence is testable.
 */
export function DeepSleepScene() {
  const prewake = useJasperStore((s) => s.cinemaPhase === 'prewake');
  return (
    <div className="fixed inset-0 z-[100] bg-black overflow-hidden select-none">
      {/* Quick manual wake button on the bottom left — no clapping needed */}
      <button
        type="button"
        onClick={() => useJasperStore.getState().triggerWake('manual')}
        className="absolute bottom-6 left-6 z-50 flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[var(--jasper-accent)]/60 bg-black/90 text-xs accent-text hover:bg-[var(--jasper-accent)]/25 transition shadow-[0_0_20px_var(--jasper-glow)] cursor-pointer font-bold"
        title="Instant Wake"
      >
        <span>⚡ Instant Wake</span>
      </button>
      {/* Pre-wake beam: a 2px vertical ray from the dot to the top of the screen */}
      {prewake && (
        <div
          className="absolute left-1/2 -translate-x-1/2 bottom-3 w-[2px] origin-bottom"
          style={{ height: 'calc(100vh - 20px)', animation: 'beamUp 0.6s cubic-bezier(0.16, 1, 0.3, 1) forwards' }}
          aria-hidden="true"
        >
          <div
            className="w-full h-full"
            style={{
              background: 'linear-gradient(to top, rgba(0,217,255,0.95), rgba(125,243,255,0.55) 45%, rgba(125,243,255,0.12) 80%, transparent 98%)',
              boxShadow: '0 0 16px rgba(0,217,255,0.8), 0 0 40px rgba(0,217,255,0.35)',
            }}
          />
        </div>
      )}

      {/* The single living element: a tiny blue dot at the bottom edge */}
      <div className="absolute left-1/2 bottom-2 -translate-x-1/2">
        <button
          type="button"
          aria-label="wake"
          title="clap"
          onClick={() => useJasperStore.getState().triggerClap()}
          className="block w-2 h-2 rounded-full cursor-pointer"
          style={{
            background: '#00d9ff',
            boxShadow: '0 0 10px #00d9ff, 0 0 28px rgba(0,217,255,0.6)',
            animation: prewake ? 'dotFlash 0.5s ease-in-out infinite' : 'sleepPulse 4s ease-in-out infinite',
          }}
        />
      </div>
    </div>
  );
}

/**
 * WakeBloom — "The Awakening" (cinemaPhase: rising | bloom).
 *
 *  • rising : the light mass rises from the bottom to the centre in 0.5s,
 *             accelerating (ease-in) — a pure kinetic pull upward.
 *  • bloom  : it detonates into a white-sky Light Bloom + 3 expanding rings
 *             + 14 light sparks, while the Arc Reactor settles into the
 *             centre. At t=1400ms the store flips to 'awake' and the hoarse
 *             voice + typewriter line start EXACTLY as the reactor lands.
 */
export function WakeBloom() {
  const phase = useJasperStore((s) => s.cinemaPhase);
  const rising = phase === 'rising';
  const blooming = phase === 'bloom';

  const sparks = useMemo(
    () =>
      Array.from({ length: 14 }, (_, i) => {
        const a = (i / 14) * Math.PI * 2 + (i % 3) * 0.21;
        const dist = 130 + (i % 5) * 48;
        return {
          x: Math.cos(a) * dist,
          y: Math.sin(a) * dist,
          d: 0.5 + (i % 4) * 0.08,
          s: 3 + (i % 3) * 2,
        };
      }),
    [],
  );

  return (
    <div className="fixed inset-0 z-[100] bg-black overflow-hidden flex items-center justify-center select-none">
      {/* ── rising: the light mass climbs bottom → centre (0.5s, accelerating) ── */}
      {rising && (
        <motion.div
          initial={{ y: '55vh', scale: 0.45, opacity: 0.9 }}
          animate={{ y: 0, scale: 1, opacity: 1 }}
          transition={{ duration: 0.5, ease: [0.55, 0.055, 0.68, 0.53] }}
          className="w-24 h-24 rounded-full"
          style={{
            background: 'radial-gradient(circle, #ffffff 0%, #bff6ff 35%, #00d9ff 70%, transparent 100%)',
            boxShadow: '0 0 60px rgba(0,217,255,0.9), 0 0 140px rgba(0,217,255,0.5)',
          }}
        />
      )}

      {/* ── bloom: the light explosion + the reactor settling ── */}
      {blooming && (
        <>
          {/* white-sky Light Bloom */}
          <motion.div
            initial={{ scale: 0.2, opacity: 1 }}
            animate={{ scale: 3.4, opacity: 0 }}
            transition={{ duration: 0.9, ease: 'easeOut' }}
            className="absolute w-64 h-64 rounded-full"
            style={{
              background:
                'radial-gradient(circle, rgba(255,255,255,0.95) 0%, rgba(125,243,255,0.8) 30%, rgba(0,217,255,0.35) 60%, transparent 75%)',
            }}
          />
          {/* expanding rings */}
          {[0, 1, 2].map((i) => (
            <motion.div
              key={i}
              initial={{ scale: 0.1, opacity: 0.9 }}
              animate={{ scale: 4 + i * 0.8, opacity: 0 }}
              transition={{ duration: 0.8 + i * 0.15, delay: i * 0.08, ease: 'easeOut' }}
              className="absolute w-40 h-40 rounded-full border-2"
              style={{ borderColor: 'rgba(125,243,255,0.8)', boxShadow: '0 0 20px rgba(0,217,255,0.6)' }}
            />
          ))}
          {/* light sparks */}
          {sparks.map((sp, i) => (
            <motion.span
              key={i}
              initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
              animate={{ x: sp.x, y: sp.y, opacity: 0, scale: 0.2 }}
              transition={{ duration: sp.d, ease: 'easeOut' }}
              className="absolute rounded-full"
              style={{ width: sp.s, height: sp.s, background: '#bff6ff', boxShadow: '0 0 10px #00d9ff' }}
            />
          ))}
          {/* the Arc Reactor settles into the centre */}
          <motion.div
            initial={{ scale: 1.25, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ duration: 0.5, delay: 0.35, ease: [0.16, 1, 0.3, 1] }}
          >
            <ArcReactor size={280} talking={false} />
          </motion.div>
        </>
      )}
    </div>
  );
}

/**
 * TypewriterLine — the spoken sentence, typed character by character.
 * Starts EXACTLY when the audio goes live (voiceLive) and stays on screen
 * after the sentence ends (the last line lingers, clean and quiet).
 */
export function TypewriterLine({ text, active }) {
  const [shown, setShown] = useState('');
  const [n, setN] = useState(0);

  useEffect(() => {
    if (!active || !text) return undefined;
    setShown(text);
    setN(0);
    const iv = setInterval(() => {
      setN((v) => {
        if (v >= text.length) { clearInterval(iv); return v; }
        return v + 1;
      });
    }, 65);
    return () => clearInterval(iv);
  }, [active, text]);

  if (!shown) return null;
  const done = n >= shown.length;
  return (
    <p key={shown} translate="no" className="notranslate text-base sm:text-lg text-zinc-100 tracking-wide text-glow min-h-[1.75rem] text-center max-w-2xl whitespace-normal break-words mx-auto px-4">
      <span>{shown.slice(0, n)}</span>
      <span
        className="text-[var(--jasper-accent)]"
        style={done ? { opacity: 0.6 } : { animation: 'caretBlink 0.8s step-end infinite' }}
      >
        ▌
      </span>
    </p>
  );
}
