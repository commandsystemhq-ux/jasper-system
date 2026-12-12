/**
 * memoryStore.js — Data access layer for the Memory Vault.
 *
 * PATTERN: "Adapter with graceful fallback".
 *  - The UI only ever calls `loadMemories()` and receives `{ source, items }`.
 *  - `source` is 'live' (backend answered) or 'sample' (offline fallback).
 *  - The page shows a badge from `source`, so the user is NEVER misled into
 *    believing sample data is real (Truth Pyramid: honesty over looking good).
 *
 * BACKEND CONTRACT (to be implemented in Priority B, FastAPI):
 *    GET /api/memory  →  [{ id, type, title, body, date, tags? }]
 *    type ∈ 'success' | 'failure' | 'lesson' | 'idea'
 *  It will be assembled from memory/lessons.json, logs/success_traces.jsonl, etc.
 */

/** Single source of truth for memory kinds: label, colour tokens, icon. */
export const MEMORY_TYPES = {
  success: { label: 'Success', icon: '✔', text: 'text-ok', border: 'border-ok/60', glow: 'shadow-[0_0_14px_rgba(34,229,139,.35)]' },
  failure: { label: 'Failure', icon: '✖', text: 'text-danger', border: 'border-danger/60', glow: 'shadow-[0_0_14px_rgba(255,59,78,.35)]' },
  lesson: { label: 'Lesson', icon: '✎', text: 'text-arc', border: 'border-arc/60', glow: 'shadow-[0_0_14px_rgba(0,217,255,.35)]' },
  idea: { label: 'Idea', icon: '✦', text: 'text-stark-gold', border: 'border-stark-gold/60', glow: 'shadow-[0_0_14px_rgba(245,179,1,.35)]' },
};

/**
 * Offline sample. Lessons are condensed from the REAL memory/lessons.json so
 * the vault looks familiar; the rest are illustrative.
 */
const SAMPLE = [
  { id: 's1', type: 'lesson', date: '2026-12-10', title: 'Testing discipline',
    body: 'Always write pytest tests and run them in the sandbox before claiming success. Never report "it works" without verified output.',
    tags: ['pytest', 'truth-pyramid'] },
  { id: 's2', type: 'lesson', date: '2026-12-10', title: 'Workspace paths',
    body: 'Workspace root is /kaggle/working/jasper/workspace; memory files live in /kaggle/working/jasper/memory.',
    tags: ['paths', 'kaggle'] },
  { id: 's3', type: 'failure', date: '2026-12-10', title: 'Old server survived a restart',
    body: 'After patching a FastAPI/uvicorn app, stop_background_server did not kill the old process. Verify the port is free before relaunching.',
    tags: ['fastapi', 'uvicorn'] },
  { id: 's4', type: 'lesson', date: '2026-12-10', title: 'PyBaMM 26.x API changes',
    body: 'Solution.data is empty and sol[name] returns a ProcessedVariable, not an array — use .entries.',
    tags: ['pybamm'] },
  { id: 's5', type: 'lesson', date: '2026-12-11', title: 'MuJoCo 4.x API changes',
    body: 'mj_inverse(model, data) now takes only 2 arguments and writes its result into data.',
    tags: ['mujoco'] },
  { id: 's6', type: 'success', date: '2026-12-11', title: 'CadQuery bracket verified',
    body: 'Rib/gusset built on the XZ plane (normal is -Y); volume checked via shape.Volume() and isInside probes.',
    tags: ['cadquery', 'cad'] },
  { id: 's7', type: 'failure', date: '2026-12-11', title: 'CadQuery Volume misuse',
    body: 'Volume is a METHOD in the installed CadQuery, not a property — calling it as an attribute crashed the check.',
    tags: ['cadquery'] },
  { id: 's8', type: 'success', date: '2026-12-11', title: 'Energy calculator + unit test',
    body: 'calculator_energy.py (E = m·c²) delivered together with test_energy.py, tests executed green.',
    tags: ['pytest'] },
  { id: 's9', type: 'idea', date: '2026-12-12', title: 'Memory-aware Hologram Workshop',
    body: 'Let Jasper pin a lesson (e.g. a CAD bug) onto the exact 3D part it concerns, visible in the Inspector.',
    tags: ['ui', '3d'] },
  { id: 's10', type: 'idea', date: '2026-12-12', title: 'Security heat-map over time',
    body: 'Chart blocked Iron-Gate events per day in the Security Matrix to expose risky workflows.',
    tags: ['security'] },
];

/** Fetch with a hard timeout so an offline backend never freezes the UI. */
async function fetchWithTimeout(url, ms = 1500) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try {
    return await fetch(url, { signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** @returns {Promise<{source:'live'|'sample', items:Array}>} newest first */
export async function loadMemories() {
  try {
    const res = await fetchWithTimeout('/api/memory');
    const type = res.headers.get('content-type') || '';
    if (res.ok && type.includes('json')) {
      const items = await res.json();
      if (Array.isArray(items)) return { source: 'live', items: sortNewest(items) };
    }
  } catch {
    /* backend not running → fall through to sample */
  }
  return { source: 'sample', items: sortNewest(SAMPLE) };
}

const sortNewest = (items) => [...items].sort((a, b) => String(b.date).localeCompare(String(a.date)));
