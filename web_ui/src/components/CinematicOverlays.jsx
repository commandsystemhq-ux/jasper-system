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
    if (this.state.err) return (<div className="min-h-screen bg-[#0a0a0a] text-red-400 flex flex-col items-center justify-center p-6 text-center"><AlertTriangle className="w-12 h-12 mb-3" /><h2 className="text-xl font-bold mb-2">System Recovery Mode</h2><p className="text-sm text-zinc-400 mb-4">{String(this.state.err?.message || 'UI Error')}</p><button onClick={() => window.location.reload()} className="px-4 py-2 border border-red-500/60 bg-red-500/10 rounded text-sm">Retry</button></div>);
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
    if (moment.type === 'success') { playHudTone('wake'); speakReact('moment_success', moment.text || '', lang === 'ar' ? 'أحسنت يا يوسف' : 'You did it, sir.', lang); }
    else { playHudTone('error'); speakReact('moment_error', moment.text || '', lang === 'ar' ? 'عفواً يا يوسف، حدث خطأ' : "I'm sorry, sir.", lang); }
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
