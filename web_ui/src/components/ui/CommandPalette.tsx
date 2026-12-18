import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, X } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';

/**
 * CommandPalette — the Ctrl+K command bar.
 *
 * Selecting "Command Center" navigates home AND calls closeHologram() so any
 * open hologram overlay is dismissed (Phase A §1.9). Every other module
 * command opens its hologram via setActiveOverlay, which App.tsx keeps in
 * sync with the real /<id> route.
 */
export default function CommandPalette() {
  const { paletteOpen, setPaletteOpen, lang, setMood, setRoutineModal, toggleLang, setActiveOverlay, closeHologram } = useJasperStore();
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
  const actions = useMemo(
    () => [
      { id: 'home', label: lang === 'ar' ? 'مركز القيادة' : 'Command Center', run: () => { navigate('/'); closeHologram(); } },
      ...overlayCommands.map((m) => ({ id: m.id, label: m.label, run: () => setActiveOverlay(m.id) })),
      { id: 'morning', label: lang === 'ar' ? 'تشغيل الطقس الصباحي' : 'Morning Routine', run: () => setRoutineModal('morning') },
      { id: 'evening', label: lang === 'ar' ? 'تشغيل طقس المساء' : 'Evening Review', run: () => setRoutineModal('evening') },
      { id: 'lang', label: lang === 'ar' ? 'تبديل اللغة EN/AR' : 'Switch AR/EN', run: () => toggleLang() },
      { id: 'm_friend', label: lang === 'ar' ? 'مزاج: صديق' : 'Mood: Friend', run: () => setMood('friend') },
      { id: 'm_serious', label: lang === 'ar' ? 'مزاج: جاد' : 'Mood: Serious', run: () => setMood('serious') },
    ],
    [lang]
  );
  const filtered = actions.filter((a) => a.label.toLowerCase().includes(q.toLowerCase()));
  if (!paletteOpen) return null;
  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-start justify-center pt-24 p-4" onClick={() => setPaletteOpen(false)}>
      <div className="w-full max-w-lg bg-zinc-950 border border-[var(--jasper-accent)] rounded-xl overflow-hidden hud-glow" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 px-4 py-3 border-b border-zinc-800">
          <Search className="w-4 h-4 accent-text" />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={lang === 'ar' ? 'ابحث عن صفحة أو أمر...' : 'Search...'}
            className="w-full bg-transparent text-sm text-white outline-none"
          />
          <button onClick={() => setPaletteOpen(false)} className="text-zinc-500 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="max-h-72 overflow-y-auto divide-y divide-zinc-900">
          {filtered.map((a) => (
            <button
              key={a.id}
              onClick={() => {
                a.run();
                setPaletteOpen(false);
                setQ('');
              }}
              className="w-full text-start px-4 py-2.5 text-sm text-zinc-200 hover:bg-[var(--jasper-accent)]/15"
            >
              {a.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
