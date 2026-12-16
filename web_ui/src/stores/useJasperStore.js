import { create } from 'zustand';
import { detectMood } from '../lib/moodEngine.js';
import { voiceSpeak, voiceStop } from '../hooks/voiceBridge.js';
import { playHudTone } from '../lib/hudTone.js';

export const MOOD_THEMES = {
  serious:     { color: '#00d9ff', glow: 'rgba(0, 217, 255, 0.35)' },
  friend:      { color: '#00ff88', glow: 'rgba(0, 255, 136, 0.35)' },
  philosopher: { color: '#aa00ff', glow: 'rgba(170, 0, 255, 0.35)' },
  sarcastic:   { color: '#ffaa00', glow: 'rgba(255, 170, 0, 0.35)' },
};

/**
 * GUARDIANS — the silent background agents that run AUTONOMOUSLY.
 * They are NOT manual buttons; they pulse quietly in the top bar.
 *   swarm     → multi-agent research/architect/auditor
 *   security  → OWASP + red-team verification
 *   skills    → skill & tool forge
 *   memory    → deep ChromaDB memory + project graph
 */
export const GUARDIANS = [
  { id: 'swarm',    label: { ar: 'السرب',   en: 'Swarm' } },
  { id: 'security', label: { ar: 'الأمان',  en: 'Security' } },
  { id: 'skills',   label: { ar: 'المهارات', en: 'Skills' } },
  { id: 'memory',   label: { ar: 'الذاكرة', en: 'Memory' } },
];

/**
 * HOLOGRAMS — the on-demand read-only display windows.
 * They open ONLY by voice (or the command palette) and close by voice or ✕.
 */
export const HOLOGRAMS = {
  workshop:    { label: { ar: 'ورشة الهولوغرام', en: 'Hologram Workshop' }, icon: '◈' },
  memory:      { label: { ar: 'خزنة الذاكرة',   en: 'Memory Vault' },      icon: '▤' },
  security:    { label: { ar: 'مصفوفة الأمان',  en: 'Security Matrix' },   icon: '⊕' },
  training:    { label: { ar: 'التدريب الذاتي',  en: 'Self-Training' },     icon: '⚡' },
  swarm:       { label: { ar: 'تحكم السرب',      en: 'Swarm Control' },     icon: '⬡' },
  engineering: { label: { ar: 'مختبر الهندسة',   en: 'Engineering Lab' },   icon: '⚙' },
  skills:      { label: { ar: 'ساحة المهارات',  en: 'Skill Forge' },       icon: '✦' },
};

const DEFAULT_API_URL = 'https://api.command-system.online';
const JASPER_DASHBOARD_KEY = '3736433d44dcdcee19161adc';

function detectApiUrl() {
  if (typeof window === 'undefined') return DEFAULT_API_URL;
  const q = window.location.search || (window.location.hash.includes('?') ? '?' + window.location.hash.split('?')[1] : '');
  const sp = new URLSearchParams(q);
  const k = sp.get('key');
  if (k) localStorage.setItem('jasper_api_key', k.trim());
  const fromUrl = sp.get('api');
  if (fromUrl) { const clean = fromUrl.trim().replace(/\/$/, ''); localStorage.setItem('jasper_api_url', clean); return clean; }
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
  // FORCE the canonical API for any non-local host (mobile phones included):
  // command-system.online domains, or anything that is not localhost/127.0.0.1.
  const h = window.location.hostname;
  const isLocal = h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0' || h === '::1';
  if (h.includes('command-system.online') || !isLocal) return DEFAULT_API_URL;
  if (window.location.protocol === 'http:') return `http://${window.location.hostname}:8000`;
  return DEFAULT_API_URL;
}

function applyTheme(lang, mood) {
  if (typeof document === 'undefined') return;
  const t = MOOD_THEMES[mood] || MOOD_THEMES.serious;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
  document.documentElement.lang = lang;
  document.documentElement.style.setProperty('--jasper-accent', t.color);
  document.documentElement.style.setProperty('--jasper-glow', t.glow);
}

// Default system language: ENGLISH (en-US / en-GB) — voice chat speaks Kokoro-82M British JARVIS Blend.
if (typeof localStorage !== 'undefined' && !localStorage.getItem('jasper_en_v2')) { localStorage.setItem('jasper_lang', 'en'); localStorage.setItem('jasper_en_v2', '1'); }
const initLang = (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_lang')) || 'en';
const initMood = (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_mood')) || 'serious';
applyTheme(initLang, initMood);

// ─────────────────────────────────────────────────────────────────────────
// LIVE NARRATIVES — every user-facing line is IMPROVISED by the server
// (/api/react) and primed at boot. The canned strings remaining in this
// file are ONLY offline last-resorts, used when the server is unreachable.
// ─────────────────────────────────────────────────────────────────────────
const liveLines = {}; // event → server-improvised line (primed at boot)

async function reactLine(st, event, context = '', fallback = '') {
  const { apiUrl, apiKey, mood, lang } = st;
  if (!apiUrl) return fallback;
  try {
    const r = await fetch(`${apiUrl}/api/react`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
      body: JSON.stringify({ event, context, mood: mood || 'serious', lang: lang || 'en' }),
    });
    if (r.ok) {
      const d = await r.json();
      if (d && d.text) return String(d.text).trim();
    }
  } catch {}
  return fallback;
}

function liveLine(event, fallback) { return liveLines[event] || fallback; }

async function primeLines() {
  const st = useJasperStore.getState();
  if (!st.apiUrl) return;
  const events = {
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

let wsRef = null;
let heardClearTimer = null;

/**
 * settleJobNotFound — the server lost the job (restart / reload / prune).
 * The raw string "Job not found" is NEVER shown to Youssef:
 *   • if the message already has steps or real text → keep it, close quietly
 *   • otherwise → one clear, respectful message asking to resend if needed
 */
function settleJobNotFound(set, get, jid, lang) {
  const cur = get().messages.find((m) => m.id === jid);
  const hasSteps = !!(cur && Array.isArray(cur.steps) && cur.steps.length > 0);
  const hasText = !!(cur && typeof cur.text === 'string' && cur.text.length > 0 && !/Executing on L40S/.test(cur.text));
  const polite = liveLine('job_lost', lang === 'ar'
    ? 'انقطع تتبع الجلسة — أعد إرسال الأمر لو لسه محتاجه.'
    : 'Session tracking was lost — resend the command if you still need it.');
  const finalText = (hasSteps || hasText) ? (cur?.text || polite) : polite;
  set((s) => {
    const rest = s.activeJobs.filter((j) => j.id !== jid);
    return {
      messages: s.messages.map((m) => (m.id === jid ? { ...m, text: finalText, ts: new Date().toLocaleTimeString().slice(0, 5) } : m)),
      activeJobs: rest,
      reactorState: rest.length === 0 ? 'idle' : s.reactorState,
      voiceState: 'idle',
      chatLoading: false,
    };
  });
  return finalText;
}

export const useJasperStore = create((set, get) => ({
  lang: initLang, mood: initMood, isAwake: true, reactorState: 'idle',
  apiUrl: detectApiUrl(),
  apiKey: (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_api_key')) || JASPER_DASHBOARD_KEY,
  wsConnected: false, paletteOpen: false, voiceEnabled: true, gestureEnabled: false, activeOverlay: null,
  // ── Cinematic state machine: sleep → prewake → rising → bloom → awake ──
  //   sleep   : pitch-black screen, one tiny blue dot pulsing at the bottom edge
  //   prewake : a clap was caught → the dot flashes + a thin beam shoots up
  //   rising  : the light mass rises from the bottom to the centre (0.5s, accelerating)
  //   bloom   : white-sky light explosion (rings + sparks), reactor settles
  //   awake   : the Arc Reactor heart + one clean command line  (DEFAULT landing view)
  cinemaPhase: 'awake',
  wakeSource: null,      // 'voice' | 'gaze' | 'clap' | 'manual'
  gazeFacing: false,     // Youssef's face is facing the camera (gaze awareness)
  faceDetected: false,   // a face is in frame
  clapArmedAt: 0,        // last clap ts — arms a response for 4s when NOT facing
  inhale: false,         // Inhale Pulse: reactor contracts (0.92) 150ms before the voice
  liveLine: '',          // the sentence currently being spoken (typewriter text)
  voiceLive: false,      // true while TTS audio is actually playing (typewriter sync)
  // ── Hidden-camera vision: true = camera running + gestures live, false = camera locked ──
  // DEFAULT OFF: hidden-camera gaze-filtering must never drop speech unless Sir
  // explicitly turns vision on ("vision on").
  visionActive: false,
  // ── Live audio level (0..1) from the Web Audio AnalyserNode — drives the Arc Reactor ──
  audioLevel: 0,
  // ── Live Heard Transcript: what the SERVER just heard (proves the mic works) ──
  heardText: '',
  heardAt: 0,
  setHeardText: (heardText) => {
    if (heardClearTimer) { clearTimeout(heardClearTimer); heardClearTimer = null; }
    set({ heardText, heardAt: heardText ? Date.now() : 0 });
    if (heardText) {
      heardClearTimer = setTimeout(() => {
        set((s) => (s.heardText === heardText ? { heardText: '', heardAt: 0 } : {}));
      }, 9000);
    }
  },
  routineModal: null, moment: null, toasts: [], feed: [], chatLoading: false,
  // ── True multi-tasking: live background jobs (chat + mic stay UNLOCKED while they run) ──
  activeJobs: [],
  upsertActiveJob: (job) => set((s) => ({ activeJobs: [...s.activeJobs.filter((j) => j.id !== job.id), job] })),
  finishActiveJob: (id) => set((s) => ({ activeJobs: s.activeJobs.filter((j) => j.id !== id) })),
  // ── New: silent guardians (all running autonomously) ──
  guardians: { swarm: true, security: true, skills: true, memory: true },
  // ── New: Auto-Mood tracking ──
  moodAuto: false,            // true = mood was set by the engine, not a manual click
  lastMoodReason: null,       // the phrase that triggered the mood (for the UI)
  // ── New: live voice state for the waveform ──
  voiceState: 'idle',         // 'idle' | 'listening' | 'thinking' | 'speaking'
  // ── Voice Lock: Youssef's REAL voiceprint (null=unknown, true/false from server) ──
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
      } catch {}
    }
    addToast('info', nextBypass
      ? (lang === 'ar' ? 'وضع الاختبار: يسمع الجميع بدون قفل' : 'Test mode: voice lock bypassed')
      : (lang === 'ar' ? 'تم تفعيل قفل البصمة ليوسف فقط' : 'Voice lock enabled (Youssef only)'));
  },
  setVoiceEnrolled: (voiceEnrolled) => set({ voiceEnrolled }),
  // ── Face Lock: Youssef's REAL faceprint (gaze wake only for the owner) ──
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
        const d = await r.json();
        set({ voiceEnrolled: !!d.enrolled });
      }
    } catch {}
    try {
      const r = await fetch(`${apiUrl}/api/face/status`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) {
        const d = await r.json();
        set({ faceEnrolled: !!d.enrolled });
      }
    } catch {}
    try {
      const r = await fetch(`${apiUrl}/api/voice/lock`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) {
        const d = await r.json();
        set({ voiceLockBypass: !d.locked });
      }
    } catch {}
  },
  messages: [],
  // LIVE boot greeting — improvised by the server at boot, never canned.
  bootGreeting: async () => {
    const st = get();
    if (st.messages.some((m) => m.role === 'assistant')) return;
    const line = liveLines.boot || await reactLine(st, 'boot', '', 'Reactor online, Sir. Awaiting your command.');
    set((s) => (s.messages.some((m) => m.role === 'assistant') ? {} : {
      messages: [{ role: 'assistant', text: line, ts: new Date().toLocaleTimeString().slice(0, 5) }],
    }));
  },
  systemStats: { ram_pct: null, load_1m: null, gpu: { name: 'N/A', temp_c: null, vram_used_mb: null, vram_total_mb: null, util_pct: null } },
  training: { running: false, stage: 'idle', progress: 0, ready_samples: 0, verified_samples: 0, last_report: {} },
  sharedMemories: [],   // LIVE only — populated by addSharedMemory, no fake seed data
  insideJokes: [],      // LIVE only — no canned jokes
  setLang: (lang) => { localStorage.setItem('jasper_lang', lang); applyTheme(lang, get().mood); set({ lang }); },
  toggleLang: () => get().setLang(get().lang === 'ar' ? 'en' : 'ar'),
  setMood: (mood, { auto = false, reason = null } = {}) => {
    if (!mood || !MOOD_THEMES[mood]) return;
    localStorage.setItem('jasper_mood', mood); applyTheme(get().lang, mood);
    set({ mood, moodAuto: auto, lastMoodReason: reason });
    if (auto) {
      const { lang } = get();
      const label = { serious: 'جاد', friend: 'صديق', philosopher: 'فيلسوف', sarcastic: 'ساخر' }[mood] || mood;
      get().addToast('info', lang === 'ar' ? `المزاج تلقائياً: ${label}` : `Auto-mood: ${label}`);
    } else {
      get().addToast('info', `Mood: ${mood}`);
    }
    const { apiUrl, apiKey } = get();
    if (apiUrl) fetch(`${apiUrl}/api/mood`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey }, body: JSON.stringify({ mood }) }).catch(() => {});
  },
  // ── Auto-Mood: analyze Youssef's words/tone and set the mood automatically ──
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
  // ── Hologram windows: open / close the on-demand read-only displays ──
  openHologram: (id) => {
    if (!HOLOGRAMS[id]) return;
    set({ activeOverlay: id });
    const { lang, addToast } = get();
    addToast('info', lang === 'ar' ? `هولوغرام: ${HOLOGRAMS[id].label.ar}` : `Hologram: ${HOLOGRAMS[id].label.en}`);
  },
  closeHologram: () => set({ activeOverlay: null }),
  // ── Pure-Void terminal drawer (voice: "Show terminal" / "Where is the build") ──
  terminalVisible: false,
  openTerminal: () => set({ terminalVisible: true }),
  closeTerminal: () => set({ terminalVisible: false }),
  // ── Holographic diagram card (voice: "Show illustration/diagram of X") ──
  diagramSubject: '',
  showDiagram: (subject) => set({ diagramSubject: subject || '' }),
  hideDiagram: () => set({ diagramSubject: '' }),
  setApiConfig: (apiUrl, apiKey) => {
    const clean = (apiUrl || '').trim().replace(/\/$/, '');
    localStorage.setItem('jasper_api_url', clean); localStorage.setItem('jasper_api_key', apiKey || '');
    set({ apiUrl: clean, apiKey: apiKey || '' }); get().connectWs();
  },
  setAwake: (isAwake) => set({ isAwake, reactorState: isAwake ? 'idle' : 'sleep', cinemaPhase: isAwake ? 'awake' : 'sleep' }),
  // ── Cinematic state machine actions ──────────────────────────────────────
  setCinemaPhase: (cinemaPhase) => set({ cinemaPhase }),
  setWakeSource: (wakeSource) => set({ wakeSource }),
  setGazeFacing: (gazeFacing) => set({ gazeFacing }),
  setFaceDetected: (faceDetected) => set({ faceDetected }),
  setClapArmedAt: (clapArmedAt) => set({ clapArmedAt }),
  setInhale: (inhale) => set({ inhale }),
  setLiveLine: (liveLine) => set({ liveLine }),
  setVoiceLive: (voiceLive) => set({ voiceLive }),
  /**
   * Clap: a sharp loud transient caught by the ambient mic.
   *  • in deep sleep  → pre-wake: the dot flashes + a beam shoots up (readiness)
   *  • always         → arms a response for 4s (valid trigger when NOT facing)
   */
  triggerClap: () => {
    const st = get();
    st.setClapArmedAt(Date.now());
    if (st.cinemaPhase === 'sleep') {
      st.setCinemaPhase('prewake');
      playHudTone('ping');
    }
  },
  /**
   * The full wake sequence (voice "wake up" / gaze / clap / manual):
   *   t=0     rising  — light mass rises bottom → centre in 0.5s (accelerating)
   *   t=500ms bloom   — white-sky light bloom, expanding rings, light sparks
   *   t=1400ms awake  — the reactor settles; EXACTLY at this moment the hoarse
   *                     voice speaks "Welcome back, Sir." (Inhale Pulse 150ms
   *                     before the voice, typewriter synced to the live audio)
   */
  triggerWake: (source = 'manual') => {
    const st = get();
    if (st.cinemaPhase === 'rising' || st.cinemaPhase === 'bloom') return;
    if (st.cinemaPhase === 'awake') { playHudTone('wake'); return; }
    const now = new Date();
    const hr = now.getHours();
    // Proper local time-of-day buckets: night 22:00–04:59, morning 05–11,
    // afternoon 12–16, evening 17–21. The spoken greeting MUST match this.
    const tod = hr >= 22 || hr < 5 ? 'night' : hr < 12 ? 'morning' : hr < 17 ? 'afternoon' : 'evening';
    const timeStr = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    // OFFLINE last-resort only — the real greeting is always improvised by
    // /api/react (which receives the true local time in its context).
    let chosenGreeting = liveLine('wake', 'I am ready when you are, Sir.');
    const reactReq = st.apiUrl
      ? fetch(`${st.apiUrl}/api/react`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'x-jasper-key': st.apiKey },
          body: JSON.stringify({
            event: 'wake',
            context: `It is ${timeStr} (${tod}) in Youssef's local time right now. Greet him warmly for the ${tod} in 6-10 clear English words. IMPORTANT: never use a greeting that contradicts this time (no "good morning" in the evening or night).`,
            mood: st.mood || 'serious',
            lang: 'en',
          }),
        }).then((r) => (r.ok ? r.json() : null)).then((d) => {
          if (d && d.text) {
            const t = String(d.text).trim();
            const low = t.toLowerCase();
            // Guard: reject a greeting that contradicts the real local time.
            const contradicts =
              ((tod === 'evening' || tod === 'night') && /good\s+(morning|afternoon)/.test(low)) ||
              (tod === 'morning' && /good\s+(evening|night)/.test(low)) ||
              (tod === 'afternoon' && /good\s+(morning|evening|night)/.test(low));
            if (t && !contradicts) chosenGreeting = t;
          }
        }).catch(() => {})
      : Promise.resolve();
    st.setWakeSource(source);
    st.setLiveLine('');
    st.setCinemaPhase('rising');
    playHudTone('wake');
    setTimeout(() => get().setCinemaPhase('bloom'), 500);
    setTimeout(async () => {
      // Wait for the server's improvised greeting (up to 8s) BEFORE speaking,
      // so the screen and JARVIS's voice ALWAYS say the exact same line.
      await Promise.race([reactReq, new Promise((r) => setTimeout(r, 8000))]);
      const s = get();
      if (s.cinemaPhase === 'sleep') return; // deep sleep was triggered while we waited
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
      cinemaPhase: 'sleep', isAwake: false, reactorState: 'sleep',
      voiceState: 'idle', liveLine: '', voiceLive: false, inhale: false,
      activeOverlay: null, routineModal: null,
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
  triggerMoment: (type, text) => { set({ moment: { type, text } }); setTimeout(() => set({ moment: null }), 3500); },
  addSharedMemory: (text, kind = 'moment') => {
    set((s) => ({ sharedMemories: [{ id: Date.now(), date: new Date().toISOString().slice(0, 10), kind, text }, ...s.sharedMemories] }));
    get().addToast('success', liveLine('memory_saved', 'Memory saved!'));
  },
  connectWs: () => {
    const { apiUrl } = get();
    if (!apiUrl) return;
    if (wsRef) { try { wsRef.close(); } catch {} }
    try {
      const ws = new WebSocket(apiUrl.replace(/^http/, 'ws') + '/ws');
      wsRef = ws;
      ws.onopen = () => {
        set({ wsConnected: true });
        // Restore live background jobs after a reload (true multi-tasking continuity)
        const { apiUrl: u, apiKey: k } = get();
        fetch(`${u}/api/jobs`, { headers: { 'x-jasper-key': k } })
          .then((r) => (r.ok ? r.json() : null))
          .then((d) => {
            if (d && Array.isArray(d.active)) {
              d.active.forEach((j) => get().upsertActiveJob({
                id: j.job_id, started_at: Date.now() - (j.elapsed_s || 0) * 1000,
                step_count: j.step_count || 0, last_tool: j.last_tool, status: 'running',
              }));
            }
          })
          .catch(() => {});
      };
      ws.onclose = () => {
        set({ wsConnected: false });
        if (wsRef === ws) setTimeout(() => get().connectWs(), 3000);
      };
      ws.onerror = () => { try { ws.close(); } catch {} };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.system) set({ systemStats: msg.system });
          if (msg.state) set((s) => ({ reactorState: s.isAwake ? (msg.state.reactor || 'idle') : 'sleep', feed: msg.state.feed?.length ? msg.state.feed : s.feed, training: { ...s.training, ...(msg.state.training || {}) } }));
          if (msg.type === 'chat_step' && msg.job_id) set((s) => ({
            messages: s.messages.map((m) => m.id === msg.job_id ? { ...m, steps: [...(m.steps || []), msg.step] } : m),
            activeJobs: s.activeJobs.map((j) => j.id === msg.job_id ? { ...j, last_tool: msg.step?.tool, step_count: (j.step_count || 0) + 1 } : j),
          }));
          if (msg.type === 'chat_done' && msg.job_id) {
            // ── "Job not found" guard: never surface the raw string ──
            if (msg.reply === 'Job not found') { settleJobNotFound(set, get, msg.job_id, get().lang); return; }
            set((s) => {
              const rest = s.activeJobs.filter((j) => j.id !== msg.job_id);
              return {
                messages: s.messages.map((m) => m.id === msg.job_id ? { ...m, text: msg.reply || 'Done.', steps: msg.steps || m.steps || [], ts: new Date().toLocaleTimeString().slice(0, 5) } : m),
                activeJobs: rest,
                reactorState: rest.length === 0 ? 'idle' : s.reactorState,
                voiceState: 'idle',
              };
            });
          }
          // ── Proactive voice alert: server improvised the line (think=False) ──
          if (msg.type === 'proactive_voice' && msg.text) {
            get().addToast('info', msg.text);
            if (!msg.job_id && get().voiceState === 'idle') {
              voiceSpeak(msg.text, get().lang);
            }
          }
          // ── Remote command: agent opens/closes a hologram window live ──
          if (msg.type === 'command') {
            if (msg.action === 'open_hologram' && msg.id) get().openHologram(msg.id);
            else if (msg.action === 'close_hologram') get().closeHologram();
          }
        } catch {}
      };
    } catch { set({ wsConnected: false }); }
  },
  fetchTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return;
    try { const r = await fetch(`${apiUrl}/api/training`, { headers: { 'x-jasper-key': apiKey } }); if (r.ok) { const d = await r.json(); set((s) => ({ training: { ...s.training, ...(d.training || {}), ready_samples: d.ready_samples, verified_samples: d.verified_samples, last_report: d.last_report || {} } })); } } catch {}
  },
  curateTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return get().addToast('warning', 'Set Server URL in Settings');
    try { const r = await fetch(`${apiUrl}/api/training/curate`, { method: 'POST', headers: { 'x-jasper-key': apiKey } }); const d = await r.json(); get().addToast('success', `Curated ${d.added} samples!`); get().fetchTraining(); } catch { get().addToast('error', 'Curate failed'); }
  },
  startTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return get().addToast('warning', 'Set Server URL in Settings');
    try { const r = await fetch(`${apiUrl}/api/training/start`, { method: 'POST', headers: { 'x-jasper-key': apiKey } }); const d = await r.json(); if (d.ok) get().triggerMoment('success', 'QLoRA Self-Training Started!'); else get().addToast('warning', d.message || 'Busy'); } catch { get().triggerMoment('error', 'Failed'); }
  },
  sendChat: async (message, webSearch = false, voice = false) => {
    const { apiUrl, apiKey, mood, lang } = get();
    // ── Auto-Mood: analyze the user's words/tone before sending ──
    get().autoMood(message);
    set((s) => ({ messages: [...s.messages.slice(-20), { role: 'user', text: message, ts: new Date().toLocaleTimeString().slice(0, 5) }], chatLoading: true, reactorState: 'thinking', voiceState: 'thinking' }));
    if (!apiUrl) {
      const fb = liveLine('offline', lang === 'ar' ? '\u0627\u0644\u0648\u0636\u0639 \u0627\u0644\u0645\u062d\u0644\u064a \u0645\u0641\u0639\u0644. \u0627\u0631\u0628\u0637 \u0631\u0627\u0628\u0637 \u0627\u0644\u0633\u064a\u0631\u0641\u0631!' : 'Local fallback mode — connect the server.');
      set((s) => ({ messages: [...s.messages, { role: 'assistant', text: fb, ts: 'LOCAL' }], chatLoading: false, reactorState: 'idle', voiceState: 'idle' }));
      return fb;
    }
    try {
      const r = await fetch(`${apiUrl}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey }, body: JSON.stringify({ message, mood, web_search: webSearch, voice }) });
      const d = await r.json();
      if (d.job_id) {
        const jid = d.job_id;
        // Track it as a live background job — chat & mic stay UNLOCKED while it runs
        get().upsertActiveJob({ id: jid, started_at: Date.now(), step_count: 0, last_tool: null, status: 'running' });
        set((s) => ({ messages: [...s.messages, { id: jid, role: 'assistant', text: liveLine('job_start', '\u26a1 Executing on L40S...'), steps: [], ts: 'LIVE' }] }));
        for (let i = 0; i < 100000; i++) {
          await new Promise((res) => setTimeout(res, 2000));
          const cur = get().messages.find((m) => m.id === jid);
          if (cur && cur.ts !== 'LIVE') return cur?.text || '';
          try {
            const jr = await fetch(`${apiUrl}/api/chat/job/${jid}`, { headers: { 'x-jasper-key': apiKey } });
            if (jr.ok) {
              const jd = await jr.json();
              // ── "Job not found" guard: never surface the raw string ──
              if (jd.reply === 'Job not found' || jd.error === 'Job not found') {
                return settleJobNotFound(set, get, jid, lang);
              }
              if (jd.done) {
                const finalReply = jd.reply || liveLine('job_done', lang === 'ar' ? 'تم التنفيذ بنجاح.' : 'Done.');
                set((s) => {
                  const rest = s.activeJobs.filter((j) => j.id !== jid);
                  return {
                    messages: s.messages.map((m) => m.id === jid ? { ...m, text: finalReply, steps: jd.steps || [], ts: new Date().toLocaleTimeString().slice(0, 5) } : m),
                    activeJobs: rest,
                    reactorState: rest.length === 0 ? 'idle' : s.reactorState,
                    voiceState: 'idle',
                  };
                });
                return finalReply;
              } else if (Array.isArray(jd.steps)) {
                set((s) => ({
                  messages: s.messages.map((m) => m.id === jid ? { ...m, steps: jd.steps } : m),
                  activeJobs: s.activeJobs.map((j) => j.id === jid ? { ...j, step_count: jd.steps?.length || j.step_count, last_tool: jd.steps?.length ? jd.steps[jd.steps.length - 1].tool : j.last_tool } : j),
                }));
              }
            }
          } catch {}
        }
        const pendingMsg = liveLine('job_pending', lang === 'ar' ? 'المهمة ما زالت تعمل في الخلفية على L40S.' : 'Task is still running on L40S in the background.');
        set((s) => ({ messages: s.messages.map((m) => m.id === jid ? { ...m, text: pendingMsg, ts: new Date().toLocaleTimeString().slice(0, 5) } : m), voiceState: 'idle' }));
        return pendingMsg;
      }
      const reply = d.reply || (lang === 'ar' ? 'تم التنفيذ.' : 'Done.');
      set((s) => ({ messages: [...s.messages, { role: 'assistant', text: reply, steps: d.steps || [], ts: new Date().toLocaleTimeString().slice(0, 5) }], chatLoading: false, reactorState: 'idle', voiceState: 'idle' }));
      return reply;
    } catch {
      const err = liveLine('offline', 'Server unreachable.');
      set((s) => ({ messages: [...s.messages, { role: 'assistant', text: err, ts: 'ERR' }], chatLoading: false, reactorState: 'idle', voiceState: 'idle' }));
      return err;
    }
  },
}));

// ── Boot: prime the LIVE narrative lines, then deliver the improvised greeting ──
if (typeof window !== 'undefined') {
  setTimeout(() => {
    try {
      primeLines().then(() => useJasperStore.getState().bootGreeting());
    } catch {}
  }, 400);
}
