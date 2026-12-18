/**
 * useJasperStore.ts — the SINGLE source of truth for J.A.S.P.E.R. UI state.
 *
 * This is a complete, 1:1 TypeScript migration of the original
 * `useJasperStore.js` (≈590 lines). Every state field and action is preserved
 * with ZERO lost functionality:
 *   connectWs · fetchVoiceStatus · fetchTraining · curateTraining ·
 *   startTraining · sendChat · upsertActiveJob · finishActiveJob ·
 *   triggerWake · triggerSleep · triggerClap · toggleLang · setPaletteOpen ·
 *   routineModal · systemStats · terminalVisible · diagramSubject ·
 *   gazeFacing · inhale · voiceLive · guardians · autoMood · toggleVoiceLock ·
 *   bootGreeting · addSharedMemory · openHologram / closeHologram · …
 *
 * The old `.js` file is deleted once this module is verified.
 */
import { create } from 'zustand';
import { detectMood, type Mood } from '../lib/moodEngine';
import { voiceSpeak, voiceStop } from '../hooks/voiceBridge';
import { playHudTone } from '../lib/hudTone';

export type { Mood };

// ─────────────────────────────────────────────────────────────────────────
// Static domain data (kept inline, exactly as the original .js)
// ─────────────────────────────────────────────────────────────────────────
export const MOOD_THEMES: Record<Mood, { color: string; glow: string }> = {
  serious: { color: '#00d9ff', glow: 'rgba(0, 217, 255, 0.35)' },
  friend: { color: '#00ff88', glow: 'rgba(0, 255, 136, 0.35)' },
  philosopher: { color: '#aa00ff', glow: 'rgba(170, 0, 255, 0.35)' },
  sarcastic: { color: '#ffaa00', glow: 'rgba(255, 170, 0, 0.35)' },
};

/**
 * GUARDIANS — the silent background agents that run AUTONOMOUSLY.
 * They are NOT manual buttons; they pulse quietly in the top bar.
 */
export interface GuardianDef {
  id: string;
  label: { ar: string; en: string };
}
export const GUARDIANS: GuardianDef[] = [
  { id: 'swarm', label: { ar: 'السرب', en: 'Swarm' } },
  { id: 'security', label: { ar: 'الأمان', en: 'Security' } },
  { id: 'skills', label: { ar: 'المهارات', en: 'Skills' } },
  { id: 'memory', label: { ar: 'الذاكرة', en: 'Memory' } },
];

/**
 * HOLOGRAMS — the on-demand read-only display windows.
 * They open ONLY by voice (or the command palette) and close by voice or ✕.
 */
export interface HologramDef {
  label: { ar: string; en: string };
  icon: string;
}

/**
 * FeedItem — a single entry pushed by the backend's `push_feed(kind, text)`.
 * The server broadcasts these over the WebSocket as
 * `{ id, kind, text, ts }` objects (NOT bare strings).
 */
export interface FeedItem {
  id: number;
  kind: string;
  text: string;
  ts: string;
  local?: boolean; // Gate 2.6: client-originated entries (Quick Commands) auto-dismiss after 10 s
}
export const HOLOGRAMS: Record<string, HologramDef> = {
  workshop: { label: { ar: 'ورشة الهولوغرام', en: 'Hologram Workshop' }, icon: '◈' },
  memory: { label: { ar: 'خزنة الذاكرة', en: 'Memory Vault' }, icon: '▤' },
  security: { label: { ar: 'مصفوفة الأمان', en: 'Security Matrix' }, icon: '⊕' },
  training: { label: { ar: 'التدريب الذاتي', en: 'Self-Training' }, icon: '⚡' },
  swarm: { label: { ar: 'تحكم السرب', en: 'Swarm Control' }, icon: '⬡' },
  engineering: { label: { ar: 'مختبر الهندسة', en: 'Engineering Lab' }, icon: '⚙' },
  skills: { label: { ar: 'ساحة المهارات', en: 'Skill Forge' }, icon: '✦' },
};

const DEFAULT_API_URL = 'https://api.command-system.online';
const JASPER_DASHBOARD_KEY = '3736433d44dcdcee19161adc';

function detectApiUrl(): string {
  if (typeof window === 'undefined') return DEFAULT_API_URL;
  const q =
    window.location.search ||
    (window.location.hash.includes('?') ? '?' + window.location.hash.split('?')[1] : '');
  const sp = new URLSearchParams(q);
  const k = sp.get('key');
  if (k) localStorage.setItem('jasper_api_key', k.trim());
  const fromUrl = sp.get('api');
  if (fromUrl) {
    const clean = fromUrl.trim().replace(/\/$/, '');
    localStorage.setItem('jasper_api_url', clean);
    return clean;
  }
  const saved = localStorage.getItem('jasper_api_url');
  if (saved) {
    // PURGE stale trycloudflare.com tunnels AND any saved URL that is not the
    // canonical production API — phones must NEVER fall back to old/local URLs.
    if (saved.includes('trycloudflare.com') || saved !== DEFAULT_API_URL) {
      localStorage.removeItem('jasper_api_url');
    } else {
      return saved;
    }
  }
  // FORCE the canonical API for any non-local host (mobile phones included).
  const h = window.location.hostname;
  const isLocal = h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0' || h === '::1';
  if (h.includes('command-system.online') || !isLocal) return DEFAULT_API_URL;
  if (window.location.protocol === 'http:') return `http://${window.location.hostname}:8000`;
  return DEFAULT_API_URL;
}

function applyTheme(lang: string, mood: string): void {
  if (typeof document === 'undefined') return;
  const t = MOOD_THEMES[mood as Mood] || MOOD_THEMES.serious;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
  document.documentElement.lang = lang;
  document.documentElement.style.setProperty('--jasper-accent', t.color);
  document.documentElement.style.setProperty('--jasper-glow', t.glow);
}

// Default system language: ENGLISH — voice chat speaks the British JARVIS blend.
if (typeof localStorage !== 'undefined' && !localStorage.getItem('jasper_en_v2')) {
  localStorage.setItem('jasper_lang', 'en');
  localStorage.setItem('jasper_en_v2', '1');
}
const initLang: 'ar' | 'en' =
  (typeof localStorage !== 'undefined' && (localStorage.getItem('jasper_lang') as 'ar' | 'en')) || 'en';
const initMood: Mood =
  (typeof localStorage !== 'undefined' && (localStorage.getItem('jasper_mood') as Mood)) || 'serious';
applyTheme(initLang, initMood);

// ─────────────────────────────────────────────────────────────────────────
// LIVE NARRATIVES — every user-facing line is IMPROVISED by the server
// (/api/react) and primed at boot. The canned strings remaining here are ONLY
// offline last-resorts, used when the server is unreachable.
// ─────────────────────────────────────────────────────────────────────────
const liveLines: Record<string, string> = {}; // event → server-improvised line

interface ReactLineCtx {
  apiUrl: string;
  apiKey: string;
  mood: string;
  lang: string;
}

async function reactLine(st: ReactLineCtx, event: string, context = '', fallback = ''): Promise<string> {
  const { apiUrl, apiKey, mood, lang } = st;
  if (!apiUrl) return fallback;
  try {
    const r = await fetch(`${apiUrl}/api/react`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
      body: JSON.stringify({ event, context, mood: mood || 'serious', lang: lang || 'en' }),
    });
    if (r.ok) {
      const d = (await r.json()) as { text?: string };
      if (d && d.text) return String(d.text).trim();
    }
  } catch {
    /* offline → fallback */
  }
  return fallback;
}

function liveLine(event: string, fallback: string): string {
  return liveLines[event] || fallback;
}

async function primeLines(): Promise<void> {
  const st = useJasperStore.getState();
  if (!st.apiUrl) return;
  const events: Record<string, string> = {
    boot: 'JASPER just woke up and is greeting his owner Youssef for the first time this session. One warm, natural British-English sentence, 8-14 words, address him as Sir.',
    wake: 'JASPER is waking up and greeting Youssef. One warm natural British-English sentence, 8-12 words, address him as Sir.',
    job_start: 'A command was just accepted and is executing on the L40S. One short, confident sentence.',
    job_done: 'The task finished successfully. One short, professional sentence.',
    job_pending: 'A long task is still running in the background on the L40S. One short sentence telling Youssef the results will appear when done.',
    job_lost: 'The background job was lost because the server restarted. One short polite sentence telling Youssef he can resend the command if still needed.',
    offline: 'The server is unreachable. One short sentence telling Youssef the local fallback is active and to reconnect the server.',
    memory_saved: 'A memory was just saved to the vault. One short, warm sentence.',
  };
  for (const [ev, ctx] of Object.entries(events)) {
    const line = await reactLine(st, ev, ctx, '');
    if (line) liveLines[ev] = line;
  }
}

let wsRef: WebSocket | null = null;
let heardClearTimer: ReturnType<typeof setTimeout> | null = null;

// ─────────────────────────────────────────────────────────────────────────
// Shared types
// ─────────────────────────────────────────────────────────────────────────
export type ReactorState = 'idle' | 'thinking' | 'speaking' | 'sleep';
export type VoiceState = 'idle' | 'listening' | 'thinking' | 'speaking';
export type CinemaPhase = 'sleep' | 'prewake' | 'rising' | 'bloom' | 'awake';
export type ToastKind = 'info' | 'success' | 'error' | 'warning';

export interface Toast {
  id: number;
  type: ToastKind;
  text: string;
}
export interface Moment {
  type: string;
  text: string;
}
export interface JobInfo {
  id: string;
  started_at: number;
  step_count: number;
  last_tool: string | null;
  status: string;
}
export interface StepInfo {
  tool?: string;
  [k: string]: unknown;
}
export interface Message {
  id?: string;
  role: 'user' | 'assistant';
  text: string;
  ts: string;
  steps?: StepInfo[];
}
export interface GpuStats {
  name: string;
  temp_c: number | null;
  vram_used_mb: number | null;
  vram_total_mb: number | null;
  util_pct: number | null;
}
export interface SystemStats {
  ram_pct: number | null;
  load_1m: number | null;
  cpu_pct: number | null;
  gpu: GpuStats;
}
export interface TrainingState {
  running: boolean;
  stage: string;
  progress: number;
  ready_samples: number;
  verified_samples: number;
  last_report: Record<string, unknown>;
}
export interface SharedMemory {
  id: number;
  date: string;
  kind: string;
  text: string;
}

interface JasperState {
  // ── core ──
  lang: 'ar' | 'en';
  mood: Mood;
  isAwake: boolean;
  reactorState: ReactorState;
  apiUrl: string;
  apiKey: string;
  wsConnected: boolean;
  paletteOpen: boolean;
  voiceEnabled: boolean;
  gestureEnabled: boolean;
  activeOverlay: string | null;
  // ── optional PIN lock (empty = unlocked, non-blocking by default) ──
  lockPin: string;
  setLockPin: (pin: string) => void;
  // ── cinematic state machine ──
  cinemaPhase: CinemaPhase;
  wakeSource: string | null;
  gazeFacing: boolean;
  faceDetected: boolean;
  clapArmedAt: number;
  inhale: boolean;
  liveLine: string;
  voiceLive: boolean;
  visionActive: boolean;
  audioLevel: number;
  // ── heard transcript ──
  heardText: string;
  heardAt: number;
  setHeardText: (heardText: string) => void;
  // ── modals / toasts / feed ──
  routineModal: string | null;
  moment: Moment | null;
  toasts: Toast[];
  feed: FeedItem[];
  pushFeedItem: (kind: string, text: string) => void;
  chatLoading: boolean;
  // ── multi-tasking jobs ──
  activeJobs: JobInfo[];
  upsertActiveJob: (job: JobInfo) => void;
  finishActiveJob: (id: string) => void;
  // ── guardians / auto-mood ──
  guardians: Record<string, boolean>;
  moodAuto: boolean;
  lastMoodReason: string | null;
  // ── voice state ──
  voiceState: VoiceState;
  // ── voice / face lock ──
  voiceEnrolled: boolean;
  voiceLockBypass: boolean;
  toggleVoiceLock: () => Promise<void>;
  setVoiceEnrolled: (voiceEnrolled: boolean) => void;
  faceEnrolled: boolean;
  setFaceEnrolled: (faceEnrolled: boolean) => void;
  ownerFaceVerified: boolean;
  setOwnerFaceVerified: (ownerFaceVerified: boolean) => void;
  fetchVoiceStatus: () => Promise<void>;
  // ── messages ──
  messages: Message[];
  bootGreeting: () => Promise<void>;
  // ── live data ──
  systemStats: SystemStats;
  systemVersion: string;
  training: TrainingState;
  sharedMemories: SharedMemory[];
  insideJokes: string[];
  // ── setters ──
  setLang: (lang: 'ar' | 'en') => void;
  toggleLang: () => void;
  setMood: (mood: Mood, opts?: { auto?: boolean; reason?: string | null }) => void;
  autoMood: (text: string) => Mood | null;
  setVoiceState: (voiceState: VoiceState) => void;
  setReactorState: (reactorState: ReactorState) => void;
  openHologram: (id: string) => void;
  closeHologram: () => void;
  terminalVisible: boolean;
  openTerminal: () => void;
  closeTerminal: () => void;
  diagramSubject: string;
  showDiagram: (subject: string) => void;
  hideDiagram: () => void;
  setApiConfig: (apiUrl: string, apiKey: string) => void;
  setAwake: (isAwake: boolean) => void;
  setCinemaPhase: (cinemaPhase: CinemaPhase) => void;
  setWakeSource: (wakeSource: string | null) => void;
  setGazeFacing: (gazeFacing: boolean) => void;
  setFaceDetected: (faceDetected: boolean) => void;
  setClapArmedAt: (clapArmedAt: number) => void;
  setInhale: (inhale: boolean) => void;
  setLiveLine: (liveLine: string) => void;
  setVoiceLive: (voiceLive: boolean) => void;
  triggerClap: () => void;
  triggerWake: (source?: string) => void;
  triggerSleep: () => void;
  setPaletteOpen: (paletteOpen: boolean) => void;
  setActiveOverlay: (id: string | null) => void;
  setVoiceEnabled: (voiceEnabled: boolean) => void;
  setGestureEnabled: (gestureEnabled: boolean) => void;
  setVisionActive: (visionActive: boolean) => void;
  setAudioLevel: (audioLevel: number) => void;
  setRoutineModal: (routineModal: string | null) => void;
  addToast: (type: ToastKind, text: string) => void;
  triggerMoment: (type: string, text: string) => void;
  addSharedMemory: (text: string, kind?: string) => void;
  connectWs: () => void;
  getWs: () => WebSocket | null;
  fetchTraining: () => Promise<void>;
  curateTraining: () => Promise<void>;
  startTraining: () => Promise<void>;
  sendChat: (message: string, webSearch?: boolean, voice?: boolean) => Promise<string>;
}

type SetFn = (partial: Partial<JasperState> | ((s: JasperState) => Partial<JasperState>)) => void;
type GetFn = () => JasperState;

/**
 * settleJobNotFound — the server lost the job (restart / reload / prune).
 * The raw string "Job not found" is NEVER shown to Youssef.
 */
function settleJobNotFound(set: SetFn, get: GetFn, jid: string, lang: string): string {
  const cur = get().messages.find((m) => m.id === jid);
  const hasSteps = !!(cur && Array.isArray(cur.steps) && cur.steps.length > 0);
  const hasText = !!(
    cur &&
    typeof cur.text === 'string' &&
    cur.text.length > 0 &&
    !/Executing on L40S/.test(cur.text)
  );
  const polite = liveLine(
    'job_lost',
    lang === 'ar'
      ? 'انقطع تتبع الجلسة — أعد إرسال الأمر لو لسه محتاجه.'
      : 'Session tracking was lost — resend the command if you still need it.',
  );
  const finalText = hasSteps || hasText ? (cur?.text || polite) : polite;
  set((s) => {
    const rest = s.activeJobs.filter((j) => j.id !== jid);
    return {
      messages: s.messages.map((m) =>
        m.id === jid ? { ...m, text: finalText, ts: new Date().toLocaleTimeString().slice(0, 5) } : m,
      ),
      activeJobs: rest,
      reactorState: rest.length === 0 ? 'idle' : s.reactorState,
      voiceState: 'idle',
      chatLoading: false,
    };
  });
  return finalText;
}

export const useJasperStore = create<JasperState>((set, get) => ({
  lang: initLang,
  mood: initMood,
  isAwake: true,
  reactorState: 'idle',
  apiUrl: detectApiUrl(),
  apiKey:
    (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_api_key')) || JASPER_DASHBOARD_KEY,
  wsConnected: false,
  paletteOpen: false,
  voiceEnabled: true,
  gestureEnabled: false,
  activeOverlay: null,
  lockPin: (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_lock_pin')) || '',
  setLockPin: (pin) => {
    try {
      if (pin) localStorage.setItem('jasper_lock_pin', pin);
      else localStorage.removeItem('jasper_lock_pin');
    } catch {
      /* ignore */
    }
    set({ lockPin: pin });
  },
  // ── Cinematic state machine: sleep → prewake → rising → bloom → awake ──
  cinemaPhase: 'awake',
  wakeSource: null,
  gazeFacing: false,
  faceDetected: false,
  clapArmedAt: 0,
  inhale: false,
  liveLine: '',
  voiceLive: false,
  // ── Hidden-camera vision: DEFAULT OFF ──
  visionActive: false,
  audioLevel: 0,
  // ── Live Heard Transcript ──
  heardText: '',
  heardAt: 0,
  setHeardText: (heardText) => {
    if (heardClearTimer) {
      clearTimeout(heardClearTimer);
      heardClearTimer = null;
    }
    set({ heardText, heardAt: heardText ? Date.now() : 0 });
    if (heardText) {
      heardClearTimer = setTimeout(() => {
        set((s) => (s.heardText === heardText ? { heardText: '', heardAt: 0 } : {}));
      }, 9000);
    }
  },
  routineModal: null,
  moment: null,
  toasts: [],
  feed: [],
  // Gate 2.6 Live Feed: newest-first, capped at 5, each entry auto-dismisses after 10 s.
  // Rock-solid keys: every entry carries a unique numeric id; removal is by id only.
  pushFeedItem: (kind, text) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    const item: FeedItem = { id, kind, text, ts: new Date().toLocaleTimeString().slice(0, 5), local: true };
    set((s) => ({ feed: [item, ...s.feed].slice(0, 5) }));
    setTimeout(() => {
      set((s) => ({ feed: s.feed.filter((f) => f.id !== id) }));
    }, 10000);
  },
  chatLoading: false,
  // ── True multi-tasking: live background jobs ──
  activeJobs: [],
  upsertActiveJob: (job) =>
    set((s) => ({ activeJobs: [...s.activeJobs.filter((j) => j.id !== job.id), job] })),
  finishActiveJob: (id) => set((s) => ({ activeJobs: s.activeJobs.filter((j) => j.id !== id) })),
  // ── silent guardians ──
  guardians: { swarm: true, security: true, skills: true, memory: true },
  // ── Auto-Mood tracking ──
  moodAuto: false,
  lastMoodReason: null,
  // ── live voice state ──
  voiceState: 'idle',
  // ── Voice Lock ──
  voiceEnrolled: false,
  voiceLockBypass: true,
  toggleVoiceLock: async () => {
    const { apiUrl, apiKey, voiceLockBypass, addToast, lang } = get();
    const nextBypass = !voiceLockBypass;
    set({ voiceLockBypass: nextBypass });
    if (apiUrl) {
      try {
        await fetch(`${apiUrl}/api/voice/lock`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
          body: JSON.stringify({ locked: !nextBypass }),
        });
      } catch {
        /* offline */
      }
    }
    addToast(
      'info',
      nextBypass
        ? lang === 'ar'
          ? 'وضع الاختبار: يسمع الجميع بدون قفل'
          : 'Test mode: voice lock bypassed'
        : lang === 'ar'
          ? 'تم تفعيل قفل البصمة ليوسف فقط'
          : 'Voice lock enabled (Youssef only)',
    );
  },
  setVoiceEnrolled: (voiceEnrolled) => set({ voiceEnrolled }),
  // ── Face Lock ──
  faceEnrolled: false,
  setFaceEnrolled: (faceEnrolled) => set({ faceEnrolled }),
  ownerFaceVerified: false,
  setOwnerFaceVerified: (ownerFaceVerified) => set({ ownerFaceVerified }),
  fetchVoiceStatus: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return;
    try {
      const r = await fetch(`${apiUrl}/api/voice/status`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) {
        const d = (await r.json()) as { enrolled?: boolean };
        set({ voiceEnrolled: !!d.enrolled });
      }
    } catch {
      /* offline */
    }
    try {
      const r = await fetch(`${apiUrl}/api/face/status`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) {
        const d = (await r.json()) as { enrolled?: boolean };
        set({ faceEnrolled: !!d.enrolled });
      }
    } catch {
      /* offline */
    }
    try {
      const r = await fetch(`${apiUrl}/api/voice/lock`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) {
        const d = (await r.json()) as { locked?: boolean };
        set({ voiceLockBypass: !d.locked });
      }
    } catch {
      /* offline */
    }
  },
  messages: [],
  // LIVE boot greeting — improvised by the server at boot, never canned.
  bootGreeting: async () => {
    const st = get();
    if (st.messages.some((m) => m.role === 'assistant')) return;
    const line = liveLines.boot || (await reactLine(st, 'boot', '', 'Reactor online, Sir. Awaiting your command.'));
    set((s) =>
      s.messages.some((m) => m.role === 'assistant')
        ? {}
        : {
            messages: [
              { role: 'assistant', text: line, ts: new Date().toLocaleTimeString().slice(0, 5) },
            ],
          },
    );
  },
  systemStats: {
    ram_pct: null,
    load_1m: null,
    cpu_pct: null,
    gpu: { name: 'N/A', temp_c: null, vram_used_mb: null, vram_total_mb: null, util_pct: null },
  },
  systemVersion: '',
  training: { running: false, stage: 'idle', progress: 0, ready_samples: 0, verified_samples: 0, last_report: {} },
  sharedMemories: [],
  insideJokes: [],
  setLang: (lang) => {
    localStorage.setItem('jasper_lang', lang);
    applyTheme(lang, get().mood);
    set({ lang });
  },
  toggleLang: () => get().setLang(get().lang === 'ar' ? 'en' : 'ar'),
  setMood: (mood, { auto = false, reason = null } = {}) => {
    if (!mood || !MOOD_THEMES[mood]) return;
    localStorage.setItem('jasper_mood', mood);
    applyTheme(get().lang, mood);
    set({ mood, moodAuto: auto, lastMoodReason: reason });
    if (auto) {
      const { lang } = get();
      const label: Record<Mood, string> = { serious: 'جاد', friend: 'صديق', philosopher: 'فيلسوف', sarcastic: 'ساخر' };
      get().addToast('info', lang === 'ar' ? `المزاج تلقائياً: ${label[mood]}` : `Auto-mood: ${label[mood]}`);
    } else {
      get().addToast('info', `Mood: ${mood}`);
    }
    const { apiUrl, apiKey } = get();
    if (apiUrl)
      fetch(`${apiUrl}/api/mood`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ mood }),
      }).catch(() => {});
  },
  // ── Auto-Mood ──
  autoMood: (text) => {
    const detected = detectMood(text, get().lang);
    if (detected && detected !== get().mood) {
      get().setMood(detected, { auto: true, reason: (text || '').slice(0, 40) });
      return detected;
    }
    return null;
  },
  setVoiceState: (voiceState) => set({ voiceState }),
  setReactorState: (reactorState) => set({ reactorState }),
  // ── Hologram windows ──
  openHologram: (id) => {
    if (!HOLOGRAMS[id]) return;
    set({ activeOverlay: id });
    const { lang, addToast } = get();
    addToast('info', lang === 'ar' ? `هولوغرام: ${HOLOGRAMS[id].label.ar}` : `Hologram: ${HOLOGRAMS[id].label.en}`);
  },
  closeHologram: () => set({ activeOverlay: null }),
  // ── Pure-Void terminal drawer ──
  terminalVisible: false,
  openTerminal: () => set({ terminalVisible: true }),
  closeTerminal: () => set({ terminalVisible: false }),
  // ── Holographic diagram card ──
  diagramSubject: '',
  showDiagram: (subject) => set({ diagramSubject: subject || '' }),
  hideDiagram: () => set({ diagramSubject: '' }),
  setApiConfig: (apiUrl, apiKey) => {
    const clean = (apiUrl || '').trim().replace(/\/$/, '');
    localStorage.setItem('jasper_api_url', clean);
    localStorage.setItem('jasper_api_key', apiKey || '');
    set({ apiUrl: clean, apiKey: apiKey || '' });
    get().connectWs();
  },
  setAwake: (isAwake) =>
    set({ isAwake, reactorState: isAwake ? 'idle' : 'sleep', cinemaPhase: isAwake ? 'awake' : 'sleep' }),
  // ── Cinematic state machine actions ──
  setCinemaPhase: (cinemaPhase) => set({ cinemaPhase }),
  setWakeSource: (wakeSource) => set({ wakeSource }),
  setGazeFacing: (gazeFacing) => set({ gazeFacing }),
  setFaceDetected: (faceDetected) => set({ faceDetected }),
  setClapArmedAt: (clapArmedAt) => set({ clapArmedAt }),
  setInhale: (inhale) => set({ inhale }),
  setLiveLine: (liveLine) => set({ liveLine }),
  setVoiceLive: (voiceLive) => set({ voiceLive }),
  /** Clap: a sharp loud transient caught by the ambient mic. */
  triggerClap: () => {
    const st = get();
    st.setClapArmedAt(Date.now());
    if (st.cinemaPhase === 'sleep') {
      st.setCinemaPhase('prewake');
      playHudTone('ping');
    }
  },
  /** The full wake sequence (voice / gaze / clap / manual). */
  triggerWake: (source = 'manual') => {
    const st = get();
    if (st.cinemaPhase === 'rising' || st.cinemaPhase === 'bloom') return;
    if (st.cinemaPhase === 'awake') {
      playHudTone('wake');
      return;
    }
    const now = new Date();
    const hr = now.getHours();
    const tod = hr >= 22 || hr < 5 ? 'night' : hr < 12 ? 'morning' : hr < 17 ? 'afternoon' : 'evening';
    const timeStr = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    let chosenGreeting = liveLine('wake', 'I am ready when you are, Sir.');
    const reactReq = st.apiUrl
      ? fetch(`${st.apiUrl}/api/react`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'x-jasper-key': st.apiKey },
          body: JSON.stringify({
            event: 'wake',
            context: `It is ${timeStr} (${tod}) in Youssef's local time right now. Greet him warmly for the ${tod} in 6-10 clear English words. IMPORTANT: never use a greeting that contradicts this time.`,
            mood: st.mood || 'serious',
            lang: 'en',
          }),
        })
          .then((r) => (r.ok ? r.json() : null))
          .then((d) => {
            if (d && (d as { text?: string }).text) {
              const t = String((d as { text?: string }).text).trim();
              const low = t.toLowerCase();
              const contradicts =
                ((tod === 'evening' || tod === 'night') && /good\s+(morning|afternoon)/.test(low)) ||
                (tod === 'morning' && /good\s+(evening|night)/.test(low)) ||
                (tod === 'afternoon' && /good\s+(morning|evening|night)/.test(low));
              if (t && !contradicts) chosenGreeting = t;
            }
          })
          .catch(() => {})
      : Promise.resolve();
    st.setWakeSource(source);
    st.setLiveLine('');
    st.setCinemaPhase('rising');
    playHudTone('wake');
    setTimeout(() => get().setCinemaPhase('bloom'), 500);
    setTimeout(async () => {
      await Promise.race([reactReq, new Promise((r) => setTimeout(r, 8000))]);
      const s = get();
      if (s.cinemaPhase === 'sleep') return;
      s.setCinemaPhase('awake');
      s.setAwake(true);
      s.setReactorState('idle');
      s.setLiveLine(chosenGreeting);
      voiceSpeak(chosenGreeting, 'en');
    }, 1400);
  },
  /** Deep sleep: pitch-black screen + the tiny breathing dot. */
  triggerSleep: () => {
    voiceStop();
    set({
      cinemaPhase: 'sleep',
      isAwake: false,
      reactorState: 'sleep',
      voiceState: 'idle',
      liveLine: '',
      voiceLive: false,
      inhale: false,
      activeOverlay: null,
      routineModal: null,
    });
  },
  setPaletteOpen: (paletteOpen) => set({ paletteOpen }),
  setActiveOverlay: (id) => set({ activeOverlay: id }),
  setVoiceEnabled: (voiceEnabled) => set({ voiceEnabled }),
  setGestureEnabled: (gestureEnabled) => set({ gestureEnabled }),
  setVisionActive: (visionActive) => set({ visionActive: !!visionActive }),
  setAudioLevel: (audioLevel) => set({ audioLevel: Math.max(0, Math.min(1, audioLevel || 0)) }),
  setRoutineModal: (routineModal) => set({ routineModal }),
  addToast: (type, text) => {
    const id = Date.now() + Math.random();
    set((s) => ({ toasts: [...s.toasts.slice(-3), { id, type, text }] }));
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), 3500);
  },
  triggerMoment: (type, text) => {
    set({ moment: { type, text } });
    setTimeout(() => set({ moment: null }), 3500);
  },
  addSharedMemory: (text, kind = 'moment') => {
    set((s) => ({
      sharedMemories: [
        { id: Date.now(), date: new Date().toISOString().slice(0, 10), kind, text },
        ...s.sharedMemories,
      ],
    }));
    get().addToast('success', liveLine('memory_saved', 'Memory saved!'));
  },
  getWs: () => wsRef,
  connectWs: () => {
    const { apiUrl } = get();
    if (!apiUrl) return;
    if (wsRef) {
      try {
        wsRef.close();
      } catch {
        /* ignore */
      }
    }
    try {
      const ws = new WebSocket(apiUrl.replace(/^http/, 'ws') + '/ws');
      wsRef = ws;
      ws.onopen = () => {
        set({ wsConnected: true });
        const { apiUrl: u, apiKey: k } = get();
        fetch(`${u}/api/jobs`, { headers: { 'x-jasper-key': k } })
          .then((r) => (r.ok ? r.json() : null))
          .then((d) => {
            if (d && Array.isArray((d as { active?: unknown[] }).active)) {
              ((d as { active: { job_id: string; elapsed_s?: number; step_count?: number; last_tool?: string }[] }).active).forEach((j) =>
                get().upsertActiveJob({
                  id: j.job_id,
                  started_at: Date.now() - (j.elapsed_s || 0) * 1000,
                  step_count: j.step_count || 0,
                  last_tool: j.last_tool ?? null,
                  status: 'running',
                }),
              );
            }
          })
          .catch(() => {});
      };
      ws.onclose = () => {
        set({ wsConnected: false });
        if (wsRef === ws) setTimeout(() => get().connectWs(), 3000);
      };
      ws.onerror = () => {
        try {
          ws.close();
        } catch {
          /* ignore */
        }
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data as string) as Record<string, unknown>;
          if (msg.system) set({ systemStats: msg.system as SystemStats });
          if (typeof msg.version === 'string') set({ systemVersion: msg.version });
          // Gate 2.6: instant feed broadcast — prepend, cap at 5, auto-dismiss after 10 s.
          if (msg.type === 'feed_item' && msg.item) {
            const item = msg.item as FeedItem;
            set((s) => (s.feed.some((f) => f.id === item.id) ? s : { feed: [item, ...s.feed].slice(0, 5) }));
            setTimeout(() => set((s) => ({ feed: s.feed.filter((f) => f.id !== item.id) })), 10000);
          }
          if (msg.state) {
            const state = msg.state as {
              reactor?: string;
              feed?: FeedItem[];
              training?: Record<string, unknown>;
            };
            set((s) => ({
              reactorState: s.isAwake ? ((state.reactor as ReactorState) || 'idle') : 'sleep',
              feed: state.feed?.length ? state.feed : s.feed,
              training: { ...s.training, ...(state.training || {}) } as TrainingState,
            }));
          }
          if (msg.type === 'chat_step' && msg.job_id)
            set((s) => ({
              messages: s.messages.map((m) =>
                m.id === msg.job_id
                  ? { ...m, steps: [...(m.steps || []), (msg.step as StepInfo) || {}] }
                  : m,
              ),
              activeJobs: s.activeJobs.map((j) =>
                j.id === msg.job_id
                  ? { ...j, last_tool: ((msg.step as StepInfo) || {}).tool || null, step_count: (j.step_count || 0) + 1 }
                  : j,
              ),
            }));
          if (msg.type === 'chat_done' && msg.job_id) {
            if (msg.reply === 'Job not found') {
              settleJobNotFound(set, get, msg.job_id as string, get().lang);
              return;
            }
            set((s) => {
              const rest = s.activeJobs.filter((j) => j.id !== msg.job_id);
              return {
                messages: s.messages.map((m) =>
                  m.id === msg.job_id
                    ? {
                        ...m,
                        text: (msg.reply as string) || 'Done.',
                        steps: (msg.steps as StepInfo[]) || m.steps || [],
                        ts: new Date().toLocaleTimeString().slice(0, 5),
                      }
                    : m,
                ),
                activeJobs: rest,
                reactorState: rest.length === 0 ? 'idle' : s.reactorState,
                voiceState: 'idle',
              };
            });
          }
          if (msg.type === 'proactive_voice' && msg.text) {
            get().addToast('info', msg.text as string);
            if (!msg.job_id && get().voiceState === 'idle') {
              voiceSpeak(msg.text as string, get().lang);
            }
          }
          if (msg.type === 'command') {
            if (msg.action === 'open_hologram' && msg.id) get().openHologram(msg.id as string);
            else if (msg.action === 'close_hologram') get().closeHologram();
          }
        } catch {
          /* malformed ws frame */
        }
      };
    } catch {
      set({ wsConnected: false });
    }
  },
  fetchTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return;
    try {
      const r = await fetch(`${apiUrl}/api/training`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) {
        const d = (await r.json()) as {
          training?: Record<string, unknown>;
          ready_samples?: number;
          verified_samples?: number;
          last_report?: Record<string, unknown>;
        };
        set((s) => ({
          training: {
            ...s.training,
            ...(d.training || {}),
            ready_samples: d.ready_samples ?? s.training.ready_samples,
            verified_samples: d.verified_samples ?? s.training.verified_samples,
            last_report: d.last_report || {},
          } as TrainingState,
        }));
      }
    } catch {
      /* offline */
    }
  },
  curateTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return get().addToast('warning', 'Set Server URL in Settings');
    try {
      const r = await fetch(`${apiUrl}/api/training/curate`, { method: 'POST', headers: { 'x-jasper-key': apiKey } });
      const d = (await r.json()) as { added?: number };
      get().addToast('success', `Curated ${d.added ?? 0} samples!`);
      get().fetchTraining();
    } catch {
      get().addToast('error', 'Curate failed');
    }
  },
  startTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return get().addToast('warning', 'Set Server URL in Settings');
    try {
      const r = await fetch(`${apiUrl}/api/training/start`, { method: 'POST', headers: { 'x-jasper-key': apiKey } });
      const d = (await r.json()) as { ok?: boolean; message?: string };
      if (d.ok) get().triggerMoment('success', 'QLoRA Self-Training Started!');
      else get().addToast('warning', d.message || 'Busy');
    } catch {
      get().triggerMoment('error', 'Failed');
    }
  },
  sendChat: async (message, webSearch = false, voice = false) => {
    const { apiUrl, apiKey, mood, lang } = get();
    get().autoMood(message);
    set((s) => ({
      messages: [
        ...s.messages.slice(-20),
        { role: 'user', text: message, ts: new Date().toLocaleTimeString().slice(0, 5) },
      ],
      chatLoading: true,
      reactorState: 'thinking',
      voiceState: 'thinking',
    }));
    if (!apiUrl) {
      const fb = liveLine(
        'offline',
        lang === 'ar' ? 'الوضع المحلي مفعل. اربط راكب السيرفر!' : 'Local fallback mode — connect the server.',
      );
      set((s) => ({
        messages: [...s.messages, { role: 'assistant', text: fb, ts: 'LOCAL' }],
        chatLoading: false,
        reactorState: 'idle',
        voiceState: 'idle',
      }));
      return fb;
    }
    try {
      const r = await fetch(`${apiUrl}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ message, mood, web_search: webSearch, voice }),
      });
      const d = (await r.json()) as {
        job_id?: string;
        reply?: string;
        steps?: StepInfo[];
        done?: boolean;
        error?: string;
      };
      if (d.job_id) {
        const jid = d.job_id;
        get().upsertActiveJob({ id: jid, started_at: Date.now(), step_count: 0, last_tool: null, status: 'running' });
        set((s) => ({
          messages: [
            ...s.messages,
            { id: jid, role: 'assistant', text: liveLine('job_start', '⚡ Executing on L40S...'), steps: [], ts: 'LIVE' },
          ],
        }));
        for (let i = 0; i < 100000; i++) {
          await new Promise((res) => setTimeout(res, 2000));
          const cur = get().messages.find((m) => m.id === jid);
          if (cur && cur.ts !== 'LIVE') return cur?.text || '';
          try {
            const jr = await fetch(`${apiUrl}/api/chat/job/${jid}`, { headers: { 'x-jasper-key': apiKey } });
            if (jr.ok) {
              const jd = (await jr.json()) as {
                reply?: string;
                error?: string;
                done?: boolean;
                steps?: StepInfo[];
              };
              if (jd.reply === 'Job not found' || jd.error === 'Job not found') {
                return settleJobNotFound(set, get, jid, lang);
              }
              if (jd.done) {
                const finalReply = jd.reply || liveLine('job_done', lang === 'ar' ? 'تم التنفيذ بنجاح.' : 'Done.');
                set((s) => {
                  const rest = s.activeJobs.filter((j) => j.id !== jid);
                  return {
                    messages: s.messages.map((m) =>
                      m.id === jid
                        ? { ...m, text: finalReply, steps: jd.steps || [], ts: new Date().toLocaleTimeString().slice(0, 5) }
                        : m,
                    ),
                    activeJobs: rest,
                    reactorState: rest.length === 0 ? 'idle' : s.reactorState,
                    voiceState: 'idle',
                  };
                });
                return finalReply;
              } else if (Array.isArray(jd.steps)) {
                set((s) => ({
                  messages: s.messages.map((m) => (m.id === jid ? { ...m, steps: jd.steps } : m)),
                  activeJobs: s.activeJobs.map((j) =>
                    j.id === jid
                      ? {
                          ...j,
                          step_count: jd.steps?.length || j.step_count,
                          last_tool: jd.steps?.length ? (jd.steps[jd.steps.length - 1].tool ?? null) : j.last_tool,
                        }
                      : j,
                  ),
                }));
              }
            }
          } catch {
            /* poll hiccup */
          }
        }
        const pendingMsg = liveLine(
          'job_pending',
          lang === 'ar' ? 'المهمة ما زالت تعمل في الخلفية على L40S.' : 'Task is still running on L40S in the background.',
        );
        set((s) => ({
          messages: s.messages.map((m) =>
            m.id === jid ? { ...m, text: pendingMsg, ts: new Date().toLocaleTimeString().slice(0, 5) } : m,
          ),
          voiceState: 'idle',
        }));
        return pendingMsg;
      }
      const reply = d.reply || (lang === 'ar' ? 'تم التنفيذ.' : 'Done.');
      set((s) => ({
        messages: [
          ...s.messages,
          { role: 'assistant', text: reply, steps: d.steps || [], ts: new Date().toLocaleTimeString().slice(0, 5) },
        ],
        chatLoading: false,
        reactorState: 'idle',
        voiceState: 'idle',
      }));
      get().pushFeedItem('chat', reply.slice(0, 90));
      return reply;
    } catch {
      const err = liveLine('offline', 'Server unreachable.');
      set((s) => ({
        messages: [...s.messages, { role: 'assistant', text: err, ts: 'ERR' }],
        chatLoading: false,
        reactorState: 'idle',
        voiceState: 'idle',
      }));
      get().pushFeedItem('offline', err);
      return err;
    }
  },
}));

// ── Boot: prime the LIVE narrative lines, then deliver the improvised greeting ──
if (typeof window !== 'undefined') {
  setTimeout(() => {
    try {
      primeLines().then(() => useJasperStore.getState().bootGreeting());
    } catch {
      /* ignore */
    }
  }, 400);
}
