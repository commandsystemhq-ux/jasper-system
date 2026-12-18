export type Lang = 'ar' | 'en';

export interface TranslationDict {
  brand: string;
  subtitle: string;
  online: string;
  offline: string;
  awake: string;
  sleeping: string;
  commandCenter: string;
  workshop: string;
  memory: string;
  security: string;
  training: string;
  swarm: string;
  engineering: string;
  nightShift: string;
  voice: string;
  skills: string;
  analytics: string;
  logs: string;
  iphone: string;
  settings: string;
  about: string;
  moods: { serious: string; friend: string; philosopher: string; sarcastic: string };
  wakeMorning: string;
  sleepNight: string;
  paletteHint: string;
  askPlaceholder: string;
  send: string;
  webSearch: string;
  gpuTemp: string;
  vram: string;
  ram: string;
  selfTrainTitle: string;
  curateBtn: string;
  startTrainBtn: string;
  installApp: string;
}

export const TRANSLATIONS: Record<Lang, TranslationDict> = {
  ar: {
    brand: 'J.A.S.P.E.R. OS',
    subtitle: 'نظام يوسف ناجي · قيادة ذكية',
    online: 'متصل L40S',
    offline: 'وضع محلي',
    awake: 'نشط',
    sleeping: 'وضع السكون',
    commandCenter: 'مركز القيادة',
    workshop: 'ورشة الهولوغرام',
    memory: 'خزنة الذاكرة',
    security: 'مصفوفة الأمان',
    training: 'التدريب الذاتي',
    swarm: 'تحكم السرب',
    engineering: 'مختبر الهندسة',
    nightShift: 'الوردية الليلية',
    voice: 'محرك الصوت',
    skills: 'ساحة المهارات',
    analytics: 'التحليلات',
    logs: 'السجلات',
    iphone: 'جسر الآيفون',
    settings: 'الإعدادات',
    about: 'عن النظام',
    moods: { serious: 'جاد', friend: 'صديق', philosopher: 'فيلسوف', sarcastic: 'ساخر' },
    wakeMorning: 'صباح الخير',
    sleepNight: 'وضع النوم',
    paletteHint: 'أوامر (Ctrl+K)',
    askPlaceholder: 'كلم J.A.S.P.E.R. أو اكتب أمر (مثلاً: افتح الورشة، درّب نفسك)...',
    send: 'إرسال',
    webSearch: 'بحث ويب',
    gpuTemp: 'حرارة L40S',
    vram: 'ذاكرة الكارت',
    ram: 'الرام',
    selfTrainTitle: 'التدريب الذاتي المستمر (QLoRA)',
    curateBtn: 'استخراج دروس من المحادثات',
    startTrainBtn: 'بدء تدريب QLoRA على L40S',
    installApp: 'تثبيت كتطبيق',
  },
  en: {
    brand: 'J.A.S.P.E.R. OS',
    subtitle: 'YOUSSEF NAGY · COMMAND CENTER',
    online: 'L40S LIVE',
    offline: 'LOCAL MODE',
    awake: 'AWAKE',
    sleeping: 'SLEEPING',
    commandCenter: 'Command Center',
    workshop: 'Hologram Workshop',
    memory: 'Memory Vault',
    security: 'Security Matrix',
    training: 'Self-Training',
    swarm: 'Swarm Control',
    engineering: 'Engineering Lab',
    nightShift: 'Night Shift',
    voice: 'Voice Engine',
    skills: 'Skill Forge',
    analytics: 'Analytics',
    logs: 'System Logs',
    iphone: 'iPhone Bridge',
    settings: 'Settings',
    about: 'About',
    moods: { serious: 'Serious', friend: 'Friend', philosopher: 'Philosopher', sarcastic: 'Sarcastic' },
    wakeMorning: 'Morning Brief',
    sleepNight: 'Sleep Mode',
    paletteHint: 'Search (Ctrl+K)',
    askPlaceholder: 'Talk to J.A.S.P.E.R. or run a command (e.g. Open Workshop)...',
    send: 'Send',
    webSearch: 'Web Search',
    gpuTemp: 'L40S Temp',
    vram: 'VRAM',
    ram: 'RAM',
    selfTrainTitle: 'Autonomous QLoRA Self-Training',
    curateBtn: 'Curate Conversations to Dataset',
    startTrainBtn: 'Start QLoRA Training on L40S',
    installApp: 'Install App',
  },
};

type Dict = Record<string, unknown>;
export const tr = (lang: Lang, path: string): string => {
  const root = TRANSLATIONS[lang] || TRANSLATIONS.en;
  const val = path.split('.').reduce<unknown>((a, k) => (a as Dict)?.[k], root);
  return typeof val === 'string' ? val : path;
};
