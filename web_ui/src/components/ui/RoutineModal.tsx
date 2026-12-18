import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Sun, Moon, X } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';
import { runMorningBriefing } from '../../hooks/useVoice';

/**
 * RoutineModal — the Morning Sequence / Evening Review dialog.
 *
 * TRUTH RULE: NO hardcoded latency numbers. The morning briefing lines are
 * fetched LIVE from the backend (runMorningBriefing → /api/briefing). While
 * that request is in flight we show an honest "linking to core…" state —
 * never a fabricated value.
 */
export default function RoutineModal() {
  const { routineModal, setRoutineModal, lang, setAwake, addSharedMemory } = useJasperStore();
  const [doneText, setDoneText] = useState('');
  const [briefing, setBriefing] = useState<string[] | null>(null);

  useEffect(() => {
    if (routineModal !== 'morning') return undefined;
    let cancelled = false;
    runMorningBriefing({ speak: true }).then((lines: string[] | null) => {
      if (!cancelled && lines) setBriefing(lines);
    });
    return () => {
      cancelled = true;
    };
  }, [routineModal]);

  if (!routineModal) return null;
  const isMorning = routineModal === 'morning';
  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4">
      <motion.div
        initial={{ opacity: 0, scale: 0.92 }}
        animate={{ opacity: 1, scale: 1 }}
        className="w-full max-w-md border border-[var(--jasper-accent)] bg-zinc-950/95 p-6 rounded-xl hud-glow"
      >
        <div className="flex justify-between items-center mb-4">
          <div className="flex items-center gap-2 accent-text font-bold">
            {isMorning ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
            <span>{isMorning ? (lang === 'ar' ? 'الطقس الصباحي' : 'Morning Sequence') : (lang === 'ar' ? 'طقس المساء' : 'Evening Review')}</span>
          </div>
          <button onClick={() => setRoutineModal(null)} className="text-zinc-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>
        {isMorning ? (
          <div className="space-y-3 text-sm text-zinc-300">
            <p className="accent-text font-semibold">
              {lang === 'ar' ? 'صباح النور يا يوسف! كيف كان نومك؟' : 'Good morning, sir. Linking to the core…'}
            </p>
            {briefing ? (
              <div className="p-3 rounded bg-black/60 border border-zinc-800 text-xs space-y-1.5">
                {briefing.map((line, i) => (
                  <p key={i} className="leading-relaxed">
                    {line}
                  </p>
                ))}
              </div>
            ) : (
              <div className="p-3 rounded bg-black/60 border border-zinc-800 text-xs space-y-1">
                <div className="text-zinc-400">
                  {lang === 'ar' ? 'جارٍ الاتصال بالنواة…' : 'Fetching live briefing from the core…'}
                </div>
              </div>
            )}
            <button
              onClick={() => {
                setAwake(true);
                setRoutineModal(null);
              }}
              className="w-full py-2 rounded bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text font-semibold"
            >
              {lang === 'ar' ? 'ابدأ اليوم بكامل القوة' : 'Engage Full Systems'}
            </button>
          </div>
        ) : (
          <div className="space-y-3 text-sm text-zinc-300">
            <p>{lang === 'ar' ? 'إيه أهم إنجاز خلصته النهاردة عشان نحفظه في الذاكرة؟' : 'What did you accomplish today?'}</p>
            <input
              value={doneText}
              onChange={(e) => setDoneText(e.target.value)}
              placeholder={lang === 'ar' ? 'اكتب ملخص اليوم...' : 'Today achievement...'}
              className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-xs text-white"
            />
            <button
              onClick={() => {
                if (doneText.trim()) addSharedMemory(doneText.trim(), 'evening');
                setDoneText('');
                setAwake(false);
                setRoutineModal(null);
              }}
              className="w-full py-2 rounded bg-purple-500/20 border border-purple-400 text-purple-200 font-semibold"
            >
              {lang === 'ar' ? 'حفظ والدخول في وضع السكون' : 'Archive & Sleep'}
            </button>
          </div>
        )}
      </motion.div>
    </div>
  );
}
