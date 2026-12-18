/**
 * voiceNav.ts — shared voice/text command-intent matcher for module navigation.
 *
 * Handles both English and Arabic commands for all 12 modules + terminal + close/back.
 * Wired into useVoice.ts (instant local handling) and CommandCenter.tsx sendChat.
 */

import { MODULES } from '../data/modules';

export interface NavResult {
  /** The module id that matched, or null if no match. */
  moduleId: string | null;
  /** The route path to navigate to, or null. */
  path: string | null;
  /** Whether this is a "close/back/home" command. */
  isClose: boolean;
  /** Whether this is a "terminal" command. */
  isTerminal: boolean;
  /** Human-readable confirmation string. */
  confirmation: string;
}

// ─── Module name aliases (EN + AR) ───────────────────────────────────────────
const MODULE_ALIASES: Record<string, string[]> = {
  workshop:    ['workshop', 'hologram', 'holo', '3d', 'cad', 'ورشة', 'هولوغرام', 'هولو'],
  memory:      ['memory', 'memories', 'rag', 'ذاكرة', 'الذاكرة', 'معلومات'],
  security:    ['security', 'secure', 'أمان', 'امن', 'حماية'],
  training:    ['training', 'train', 'تدريب', 'تدريبات'],
  swarm:       ['swarm', 'agents', 'سرب', 'وكلاء'],
  engineering: ['engineering', 'engineer', 'physics', 'مهندس', 'هندسة', 'فيزياء'],
  'night-shift': ['night', 'sleep', 'dream', 'night shift', 'ليل', 'نوم', 'أحلام', 'احلام', 'وردية'],
  voice:       ['voice', 'audio', 'صوت', 'الصوت', 'مايك'],
  skills:      ['skills', 'skill', 'مهارات', 'مهاره'],
  analytics:   ['analytics', 'stats', 'تحليلات', 'تحليل'],
  logs:        ['logs', 'log', 'سجلات', 'سجل'],
  iphone:      ['ios', 'iphone', 'apple', 'ايفون', 'آيفون', 'ايبوس', 'جسر'],
};

// ─── Close/back aliases ───────────────────────────────────────────────────────
const CLOSE_ALIASES = [
  'close', 'back', 'go home', 'home', 'command center', 'dismiss', 'exit',
  'اقفل', 'ارجع', 'اغلاق', 'رجوع', 'الرئيسية', 'الرئيسيه',
];

// ─── Terminal aliases ─────────────────────────────────────────────────────────
const TERMINAL_ALIASES = ['terminal', 'show terminal', 'open terminal', 'dismiss terminal', 'hide terminal', 'تيرمينال', 'طرفية'];

// ─── Open/show/go-to prefixes ─────────────────────────────────────────────────
const OPEN_PREFIXES_EN = ['open', 'show', 'go to', 'goto', 'view', 'launch', 'start'];
const OPEN_PREFIXES_AR = ['افتح', 'وريني', 'روح لـ', 'روح', 'اعرض', 'شغل', 'افتحي'];

function normalise(text: string): string {
  return text
    .toLowerCase()
    .replace(/[؟?!.,،؛;:'"“”''\-–—]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function stripOpenPrefix(norm: string): string {
  for (const p of OPEN_PREFIXES_EN) {
    if (norm.startsWith(p + ' ')) return norm.slice(p.length + 1).trim();
  }
  for (const p of OPEN_PREFIXES_AR) {
    if (norm.startsWith(p + ' ')) return norm.slice(p.length + 1).trim();
  }
  return norm;
}

/**
 * Whole-word / whole-phrase matching: the alias must appear as complete
 * space-delimited tokens, never as a loose substring inside another word
 * (e.g. "backspace" no longer matches "back"). Works for both English and
 * Arabic because Arabic tokens are also space-delimited.
 */
function containsWord(haystack: string, needle: string): boolean {
  return (` ${haystack} `).includes(` ${needle} `);
}

function matchModule(norm: string): string | null {
  const stripped = stripOpenPrefix(norm);
  const candidates = stripped === norm ? [norm] : [norm, stripped];
  for (const [id, aliases] of Object.entries(MODULE_ALIASES)) {
    for (const alias of aliases) {
      if (candidates.some((h) => containsWord(h, alias))) {
        return id;
      }
    }
  }
  return null;
}

function matchClose(norm: string): boolean {
  return CLOSE_ALIASES.some((a) => containsWord(norm, a));
}

function matchTerminal(norm: string): boolean {
  return TERMINAL_ALIASES.some((a) => containsWord(norm, a));
}

/**
 * Main entry point — call this with any user text/voice transcript.
 * Returns a NavResult describing what to do, or null if no navigation intent.
 */
export function tryLocalNavigationCommand(text: string): NavResult | null {
  if (!text) return null;
  const norm = normalise(text);
  // HARD GUARD: never hijack real prompts/questions. Only short, single-line
  // spoken commands may navigate — multi-line text, long questions (>60 chars)
  // or wordy sentences (>7 words) are always passed through to the chat model.
  if (text.includes('\n') || text.trim().length > 60 || norm.split(' ').length > 7) return null;
  if (!norm) return null;

  // Close/back
  if (matchClose(norm)) {
    return { moduleId: null, path: null, isClose: true, isTerminal: false, confirmation: 'Returning to command center, Sir.' };
  }

  // Terminal
  if (matchTerminal(norm)) {
    return { moduleId: null, path: null, isClose: false, isTerminal: true, confirmation: 'Opening terminal, Sir.' };
  }

  // Module open
  const moduleId = matchModule(norm);
  if (moduleId) {
    const mod = MODULES.find((m) => m.id === moduleId);
    if (mod) {
      const label = mod.label;
      return { moduleId, path: mod.path, isClose: false, isTerminal: false, confirmation: `Opening ${label}, Sir.` };
    }
  }

  return null;
}