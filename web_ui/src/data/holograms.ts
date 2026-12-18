export interface HologramMeta {
  label: { ar: string; en: string };
  icon: string;
}

/**
 * HOLOGRAMS — the on-demand read-only display windows.
 * They open ONLY by voice (or the command palette) and close by voice or ✕.
 */
export const HOLOGRAMS: Record<string, HologramMeta> = {
  workshop: { label: { ar: 'ورشة الهولوغرام', en: 'Hologram Workshop' }, icon: '◈' },
  memory: { label: { ar: 'خزنة الذاكرة', en: 'Memory Vault' }, icon: '▤' },
  security: { label: { ar: 'مصفوفة الأمان', en: 'Security Matrix' }, icon: '⊕' },
  training: { label: { ar: 'التدريب الذاتي', en: 'Self-Training' }, icon: '⚡' },
  swarm: { label: { ar: 'تحكم السرب', en: 'Swarm Control' }, icon: '⬡' },
  engineering: { label: { ar: 'مختبر الهندسة', en: 'Engineering Lab' }, icon: '⚙' },
  skills: { label: { ar: 'ساحة المهارات', en: 'Skill Forge' }, icon: '✦' },
};
