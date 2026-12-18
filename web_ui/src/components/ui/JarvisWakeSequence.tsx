import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Cpu, Zap, Activity, CheckCircle2 } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';
import { playHudTone, runMorningBriefing } from '../../hooks/useVoice';
import ArcReactor from '../jasper/ArcReactor';

/**
 * JarvisWakeSequence — Cinematic boot animation.
 * Arc Reactor ignites → systems check → "I'm ready, sir."
 */
export default function JarvisWakeSequence({ show, onDone }: { show: boolean; onDone?: () => void }) {
  const lang = useJasperStore((s) => s.lang);
  const [phase, setPhase] = useState(0);
  const [briefing, setBriefing] = useState<string[] | null>(null);

  useEffect(() => {
    if (!show) {
      setPhase(0);
      setBriefing(null);
      return undefined;
    }
    playHudTone('wake');
    // Smart wake-up briefing: speak + display 2 Egyptian lines (L40S + git + training)
    runMorningBriefing({ speak: true }).then((lines: string[] | null) => {
      if (lines) setBriefing(lines);
    });
    const t1 = setTimeout(() => setPhase(1), 800);
    const t2 = setTimeout(() => setPhase(2), 2000);
    const t3 = setTimeout(() => setPhase(3), 3200);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
    };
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
            <p key={i} className="text-xs text-zinc-300 leading-relaxed">
              {line}
            </p>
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
