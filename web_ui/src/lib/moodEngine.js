/**
 * moodEngine.js — Auto-Mood detection for J.A.S.P.E.R.
 *
 * Analyzes Youssef's words AND tone to pick the right mood automatically:
 *   serious     → cyan    (#00d9ff)  "يلا نشتغل", technical, work, code, deploy
 *   friend      → green   (#00ff88)  casual, friendly, relaxed, "تعبان", "مبسوط"
 *   philosopher → purple  (#aa00ff)  deep thinking, "لماذا", meaning, life, wisdom
 *   sarcastic   → gold    (#ffaa00)  joking, teasing, "هزار", "يا سلام", "haha"
 *
 * SCORING: each keyword hit adds points weighted by keyword length (longer =
 * stronger signal). The mood with the highest score wins. Tone heuristics
 * (exclamation, questions, laughter, sentence length) add bonus points.
 *
 * This is a PURE function — no React, no store — so it can be unit-tested and
 * reused by both the voice loop and the text chat.
 */

const KEYWORDS = {
  serious: {
    ar: [
      'يلا نشتغل', 'نشتغل', 'شغل', 'مهم', 'عاجل', 'مشروع', 'كود', 'برمجة',
      'تصحيح', 'خطأ', 'نشر', 'تحسين', 'أداء', 'سرعة', 'محاكاة', 'معادلة',
      'هندسة', 'تصميم', 'بنية', 'معمارية', 'سيرفر', 'قاعدة بيانات',
      'تدريب', 'نموذج', 'نظام', 'خطة', 'خطة عمل', 'مهمة', 'تنفيذ', 'إصلاح',
      'تحليل', 'قياس', 'اختبار', 'نسخ احتياطي', 'أمان', 'تشفير', 'معماري',
      'تيرمينال', 'واجهة', 'بناء', 'أمر', 'مشغل', 'تطوير', 'سكريبت',
    ],
    en: [
      'work', 'task', 'urgent', 'project', 'code', 'coding', 'debug', 'bug',
      'fix', 'deploy', 'optimize', 'performance', 'speed', 'simulation',
      'equation', 'engineering', 'design', 'architecture', 'api', 'server',
      'database', 'training', 'model', 'build', 'implement', 'refactor',
      'test', 'plan', 'execute', 'analyze', 'measure', 'secure', 'encrypt',
      'git', 'react', 'python', 'terminal', 'ui', 'command', 'script',
    ],
  },
  friend: {
    ar: [
      'تعبان', 'مبسوط', 'سعيد', 'حلو', 'يا صديقي', 'يا جارفيس', 'أهلا',
      'مرحبا', 'كيفك', 'إيه الأخبار', 'تمام', 'ممتاز', 'شكرا', 'يعني',
      'بص يا', 'يا حبيبي', 'يا غالي', 'ضحك', 'مزح', 'هزار', 'ضحكنا',
      'مستريح', 'رايق', 'هادي', 'مريح', 'يلا', 'ههه', 'هاها', 'يا ريت',
      'بجد', 'والله', 'يا عم', 'يا جدع', 'يا حلو', 'يا راجل', 'يا بطل',
    ],
    en: [
      'tired', 'happy', 'glad', 'nice', 'cool', 'friend', 'hello', 'hi',
      'hey', 'how are you', 'news', 'great', 'awesome', 'thanks', 'thank you',
      'lol', 'haha', 'joke', 'fun', 'relaxed', 'chill', 'calm', 'comfortable',
      'buddy', 'mate', 'dude', 'man', 'bro', 'yep', 'yeah', 'sure',
    ],
  },
  philosopher: {
    ar: [
      'فكر', 'فلسفة', 'لماذا', 'ليش', 'عشان', 'معنى', 'حكمة', 'حياة',
      'وجود', 'كون', 'عقل', 'روح', 'تأمل', 'تفكر', 'سؤال', 'ما هو',
      'ما معنى', 'الغرض', 'الهدف', 'الذات', 'الوعي', 'الحرية', 'الحقيقة',
      'الجمال', 'الخير', 'الشر', 'الزمن', 'الوقت', 'المصير', 'القدر',
      'الكون', 'الوجود', 'العقل', 'الروح', 'النفس', 'القلب', 'العاطفة',
    ],
    en: [
      'think', 'philosophy', 'why', 'meaning', 'wisdom', 'life', 'existence',
      'universe', 'mind', 'soul', 'contemplate', 'question', 'purpose',
      'goal', 'self', 'consciousness', 'freedom', 'truth', 'beauty', 'good',
      'evil', 'time', 'destiny', 'fate', 'what is', 'what does', 'sense',
      'meaning of', 'purpose of', 'nature of',
    ],
  },
  sarcastic: {
    ar: [
      'تهريج', 'هزار', 'ضحك', 'هههه', 'هاهاها', 'يا سلام', 'طبعا', 'أكيد',
      'بالتأكيد', 'لا مشكله', 'مفيش', 'يعني كده', 'واو', 'يا إلهي', 'يا رب',
      'يا عم', 'يا عمي', 'يا جدع', 'يا حلو', 'يا راجل', 'يا بطل', 'يا سيدي',
      'يا باشا', 'يا فندم', 'يا معاليك', 'يا معلم', 'يا أستاذ', 'يا دكتور',
      'يا مهندس', 'يا بطل', 'يا بطل', 'يا بطل', 'يا بطل', 'يا بطل',
    ],
    en: [
      'joke', 'kidding', 'joking', 'sarcastic', 'oh really', 'sure',
      'of course', 'wow', 'oh my god', 'oh my', 'yeah right', 'no problem',
      'whatever', 'haha', 'lol', 'omg', 'wow', 'nice', 'great job',
      'well done', 'congrats', 'bravo', 'excellent', 'impressive',
      'amazing', 'incredible', 'unbelievable', 'as if', 'right', 'cool cool',
    ],
  },
};

/**
 * TECH_LOCK — the HARD technical gate.
 * If ANY of these work/programming words appears (Arabic or English), the
 * mood is locked to `serious` (cyan) — a casual word like "يلا" can NEVER
 * flip a work message to green `friend`.
 */
const TECH_LOCK = {
  ar: [
    'كود', 'برمجة', 'سيرفر', 'تيرمينال', 'واجهة', 'بناء', 'خطأ', 'أمر',
    'نشر', 'إصلاح', 'تصحيح', 'مشروع', 'مهمة', 'تنفيذ', 'اختبار', 'معمارية',
    'بنية', 'هندسة', 'قاعدة بيانات', 'نظام', 'أداء', 'سرعة', 'محاكاة',
    'معادلة', 'تدريب', 'نموذج', 'تحليل', 'قياس', 'أمان', 'تشفير', 'عاجل',
    'مهم', 'شغل', 'تطوير', 'سكريبت', 'مشغل',
  ],
  en: [
    'code', 'coding', 'server', 'terminal', 'build', 'fix', 'deploy',
    'react', 'python', 'git', 'debug', 'bug', 'api', 'database', 'work',
    'task', 'urgent', 'project', 'optimize', 'performance', 'simulation',
    'equation', 'engineering', 'architecture', 'training', 'model',
    'implement', 'refactor', 'test', 'plan', 'execute', 'analyze',
    'measure', 'secure', 'encrypt', 'ui', 'command', 'script',
  ],
};

/** Word-boundary match for English keywords (so "ui" never matches "build"). */
function hasEnWord(t, kw) {
  return new RegExp(`\\b${kw}\\b`).test(t);
}

/**
 * detectMood — returns the best-matching mood for the given text, or null.
 * @param {string} text  Youssef's utterance (voice transcript or typed chat).
 * @param {string} lang  'ar' | 'en' — which keyword list to weight first.
 * @returns {'serious'|'friend'|'philosopher'|'sarcastic'|null}
 */
export function detectMood(text, lang = 'ar') {
  if (!text || typeof text !== 'string') return null;
  const t = text.toLowerCase().trim();
  if (t.length < 2) return null;

  // ── 0. HARD TECHNICAL LOCK: any work message is ALWAYS serious ──
  //      "يلا" / "هزار" / any casual word can never override a work context.
  if (
    TECH_LOCK.ar.some((kw) => t.includes(kw)) ||
    TECH_LOCK.en.some((kw) => hasEnWord(t, kw))
  ) {
    return 'serious';
  }

  const scores = { serious: 0, friend: 0, philosopher: 0, sarcastic: 0 };

  // ── 1. Keyword scoring (both languages, primary lang gets a boost) ──
  //      serious/work keywords carry extra weight (×3) — work context is a
  //      stronger signal than casual chatter.
  for (const [mood, lists] of Object.entries(KEYWORDS)) {
    const primary = lists[lang] || lists.ar;
    const secondary = lists[lang === 'ar' ? 'en' : 'ar'] || [];
    const w = mood === 'serious' ? 3 : 2;
    for (const kw of primary) {
      if (t.includes(kw.toLowerCase())) scores[mood] += kw.length * w;
    }
    for (const kw of secondary) {
      if (t.includes(kw.toLowerCase())) scores[mood] += kw.length;
    }
  }

  // ── 2. Tone heuristics ──
  const exclam = (t.match(/!/g) || []).length;
  const questions = (t.match(/\?|لماذا|ليش|عشان|ما هو|ما معنى/g) || []).length;
  const laughter = /ههه+|هاها+|haha+|lol|😂|😅|🤣/.test(t);
  const short = t.length < 12;
  const long = t.length > 80;

  if (exclam >= 2) scores.serious += 6;                 // urgent / commanding
  if (questions >= 1) scores.philosopher += 5;          // asking "why"
  if (laughter) scores.sarcastic += 8;                  // clearly joking
  if (short && (scores.friend > 0 || scores.sarcastic > 0)) {
    scores.friend += 3; scores.sarcastic += 3;          // short = casual
  }
  if (long && scores.serious > 0) scores.serious += 4;  // long = detailed/technical

  // ── 3. Pick the winner (must beat a small threshold to avoid noise) ──
  let best = null, bestScore = 0;
  for (const [mood, s] of Object.entries(scores)) {
    if (s > bestScore) { bestScore = s; best = mood; }
  }
  return bestScore >= 4 ? best : null;
}

/**
 * moodLabel — human-readable label for a mood (used in UI + voice).
 */
export function moodLabel(mood, lang = 'ar') {
  const L = {
    serious:     { ar: 'جاد',     en: 'Serious' },
    friend:      { ar: 'صديق',    en: 'Friend' },
    philosopher: { ar: 'فيلسوف',  en: 'Philosopher' },
    sarcastic:   { ar: 'ساخر',    en: 'Sarcastic' },
  };
  return L[mood]?.[lang] || L.serious[lang];
}
