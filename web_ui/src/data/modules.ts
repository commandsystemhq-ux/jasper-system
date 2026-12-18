export interface ModuleDef {
  id: string;
  path: string;
  label: string;
  labelAr: string;
  short: string;
  icon: string;
  ready: boolean;
}

export const MODULES: ModuleDef[] = [
  { id: 'workshop', path: '/workshop', label: 'Hologram Workshop', labelAr: 'ورشة الهولوغرام', short: 'HOLO', icon: '◈', ready: true },
  { id: 'memory', path: '/memory', label: 'Memory Vault', labelAr: 'خزنة الذاكرة', short: 'MEM', icon: '▤', ready: true },
  { id: 'security', path: '/security', label: 'Security Matrix', labelAr: 'مصفوفة الأمان', short: 'SEC', icon: '⊕', ready: true },
  { id: 'training', path: '/training', label: 'Self-Training Lab', labelAr: 'التدريب الذاتي', short: 'TRN', icon: '⚡', ready: true },
  { id: 'swarm', path: '/swarm', label: 'Swarm Control', labelAr: 'تحكم السرب', short: 'SWM', icon: '⬡', ready: true },
  { id: 'engineering', path: '/engineering', label: 'Engineering Lab', labelAr: 'مختبر الهندسة', short: 'ENG', icon: '⚙', ready: true },
  { id: 'night-shift', path: '/night-shift', label: 'Night Shift', labelAr: 'الوردية الليلية', short: 'NGT', icon: '☾', ready: true },
  { id: 'voice', path: '/voice', label: 'Voice Engine', labelAr: 'محرك الصوت', short: 'VOX', icon: '♪', ready: true },
  { id: 'skills', path: '/skills', label: 'Skill Forge', labelAr: 'ساحة المهارات', short: 'SKL', icon: '✦', ready: true },
  { id: 'analytics', path: '/analytics', label: 'Analytics', labelAr: 'التحليلات', short: 'ANL', icon: '▥', ready: true },
  { id: 'logs', path: '/logs', label: 'System Logs', labelAr: 'سجلات النظام', short: 'LOG', icon: '≡', ready: true },
  { id: 'iphone', path: '/iphone', label: 'iPhone Bridge', labelAr: 'جسر الآيفون', short: 'IOS', icon: '▣', ready: true },
];
