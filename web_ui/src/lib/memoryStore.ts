/**
 * memoryStore.ts — Data access layer for the Memory Vault.
 *
 * PATTERN: "Adapter with graceful fallback".
 *  - The UI only ever calls `loadMemories()` and receives `{ source, items }`.
 *  - `source` is 'live' (backend answered) or 'sample' (offline fallback).
 *  - The page shows a badge from `source`, so the user is NEVER misled into
 *    believing sample data is real (Truth Pyramid: honesty over looking good).
 *
 * BACKEND CONTRACT (FastAPI):
 *    GET /api/memory  →  [{ id, type, title, body, date, tags? }]
 *    type ∈ 'success' | 'failure' | 'lesson' | 'idea'
 */

export type MemoryKind = 'success' | 'failure' | 'lesson' | 'idea';

export interface MemoryItem {
  id: string | number;
  type: MemoryKind;
  title: string;
  body: string;
  date: string;
  tags?: string[];
}

/** Single source of truth for memory kinds: label, colour tokens, icon. */
export const MEMORY_TYPES: Record<
  MemoryKind,
  { label: string; icon: string; text: string; border: string; glow: string }
> = {
  success: {
    label: 'Success',
    icon: '✔',
    text: 'text-ok',
    border: 'border-ok/60',
    glow: 'shadow-[0_0_14px_rgba(0,255,136,.35)]',
  },
  failure: {
    label: 'Failure',
    icon: '✖',
    text: 'text-danger',
    border: 'border-danger/60',
    glow: 'shadow-[0_0_14px_rgba(255,51,102,.35)]',
  },
  lesson: {
    label: 'Lesson',
    icon: '✎',
    text: 'text-arc',
    border: 'border-arc/60',
    glow: 'shadow-[0_0_14px_rgba(0,217,255,.35)]',
  },
  idea: {
    label: 'Idea',
    icon: '✦',
    text: 'text-warn',
    border: 'border-warn/60',
    glow: 'shadow-[0_0_14px_rgba(255,170,0,.35)]',
  },
};

/**
 * Offline sample. Lessons are condensed from the REAL memory/lessons.json so
 * the vault looks familiar; the rest are illustrative.
 */
const SAMPLE: MemoryItem[] = [];

/** Fetch with a hard timeout so an offline backend never freezes the UI. */
async function fetchWithTimeout(url: string, ms = 1500): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try {
    return await fetch(url, { signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

export interface MemoryLoadResult {
  source: 'live' | 'sample';
  items: MemoryItem[];
}

/** @returns newest first */
export async function loadMemories(): Promise<MemoryLoadResult> {
  try {
    const res = await fetchWithTimeout('/api/memory');
    const type = res.headers.get('content-type') || '';
    if (res.ok && type.includes('json')) {
      const items = (await res.json()) as MemoryItem[];
      if (Array.isArray(items)) return { source: 'live', items: sortNewest(items) };
    }
  } catch {
    /* backend not running → fall through to sample */
  }
  return { source: 'sample', items: sortNewest(SAMPLE) };
}

const sortNewest = (items: MemoryItem[]): MemoryItem[] =>
  [...items].sort((a, b) => String(b.date).localeCompare(String(a.date)));
