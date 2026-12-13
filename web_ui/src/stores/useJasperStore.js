import { create } from 'zustand';

export const MOOD_THEMES = {
  serious:     { color: '#00d9ff', glow: 'rgba(0, 217, 255, 0.35)' },
  friend:      { color: '#00ff88', glow: 'rgba(0, 255, 136, 0.35)' },
  philosopher: { color: '#aa00ff', glow: 'rgba(170, 0, 255, 0.35)' },
  sarcastic:   { color: '#ffaa00', glow: 'rgba(255, 170, 0, 0.35)' },
};

function detectApiUrl() {
  if (typeof window === 'undefined') return '';
  const q = window.location.search || (window.location.hash.includes('?') ? '?' + window.location.hash.split('?')[1] : '');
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
  if (saved) return saved;
  if (window.location.protocol === 'http:') return `http://${window.location.hostname}:8000`;
  return '';
}

function applyTheme(lang, mood) {
  if (typeof document === 'undefined') return;
  const t = MOOD_THEMES[mood] || MOOD_THEMES.serious;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
  document.documentElement.lang = lang;
  document.documentElement.style.setProperty('--jasper-accent', t.color);
  document.documentElement.style.setProperty('--jasper-glow', t.glow);
}

const initLang = (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_lang')) || 'ar';
const initMood = (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_mood')) || 'serious';
applyTheme(initLang, initMood);
let wsRef = null;

export const useJasperStore = create((set, get) => ({
  lang: initLang, mood: initMood, isAwake: true, reactorState: 'idle',
  apiUrl: detectApiUrl(),
  apiKey: (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_api_key')) || '',
  wsConnected: false, paletteOpen: false, voiceEnabled: false, gestureEnabled: false,
  routineModal: null, moment: null, toasts: [], feed: [], chatLoading: false,
  messages: [{ role: 'assistant', text: 'أهلاً يا يوسف! نظام J.A.S.P.E.R. جاهز ومستني أوامرك.', ts: 'LIVE' }],
  systemStats: { ram_pct: 4.9, load_1m: 0.0, gpu: { name: 'NVIDIA L40S', temp_c: 33, vram_used_mb: 19093, vram_total_mb: 46068, util_pct: 0 } },
  training: { running: false, stage: 'idle', progress: 0, ready_samples: 0, verified_samples: 0, last_report: {} },
  sharedMemories: [
    { id: 1, date: '2026-12-13', kind: 'milestone', text: 'تشغيل J.A.S.P.E.R. على NVIDIA L40S بسرعة 0.35 ثانية' },
    { id: 2, date: '2026-12-12', kind: 'architecture', text: 'بناء 45+ أداة ومصفوفة الأمان والورشة الثلاثية الأبعاد' },
  ],
  insideJokes: [
    { id: 1, context: 'Kaggle OOM', joke: 'كارت T4 كان بينهار عند 22 جيجا.. دلوقتي معانا 46 جيجا يا هندسة!' },
    { id: 2, context: 'Cold Start', joke: 'أول رسالة بتتمطّع بس.. التانية بتطير في 0.35 ثانية!' },
  ],
  setLang: (lang) => { localStorage.setItem('jasper_lang', lang); applyTheme(lang, get().mood); set({ lang }); },
  toggleLang: () => get().setLang(get().lang === 'ar' ? 'en' : 'ar'),
  setMood: (mood) => {
    localStorage.setItem('jasper_mood', mood); applyTheme(get().lang, mood); set({ mood });
    get().addToast('info', get().lang === 'ar' ? `تم تفعيل وضع: ${mood}` : `Mood: ${mood}`);
    const { apiUrl, apiKey } = get();
    if (apiUrl) fetch(`${apiUrl}/api/mood`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey }, body: JSON.stringify({ mood }) }).catch(() => {});
  },
  setApiConfig: (apiUrl, apiKey) => {
    const clean = (apiUrl || '').trim().replace(/\/$/, '');
    localStorage.setItem('jasper_api_url', clean); localStorage.setItem('jasper_api_key', apiKey || '');
    set({ apiUrl: clean, apiKey: apiKey || '' }); get().connectWs();
  },
  setAwake: (isAwake) => set({ isAwake, reactorState: isAwake ? 'idle' : 'sleep' }),
  setPaletteOpen: (paletteOpen) => set({ paletteOpen }),
  setVoiceEnabled: (voiceEnabled) => set({ voiceEnabled }),
  setGestureEnabled: (gestureEnabled) => set({ gestureEnabled }),
  setRoutineModal: (routineModal) => set({ routineModal }),
  addToast: (type, text) => {
    const id = Date.now() + Math.random();
    set((s) => ({ toasts: [...s.toasts.slice(-3), { id, type, text }] }));
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), 3500);
  },
  triggerMoment: (type, text) => { set({ moment: { type, text } }); setTimeout(() => set({ moment: null }), 3500); },
  addSharedMemory: (text, kind = 'moment') => {
    set((s) => ({ sharedMemories: [{ id: Date.now(), date: new Date().toISOString().slice(0, 10), kind, text }, ...s.sharedMemories] }));
    get().addToast('success', get().lang === 'ar' ? 'تم حفظ الذكرى!' : 'Memory saved!');
  },
  connectWs: () => {
    const { apiUrl } = get();
    if (!apiUrl) return;
    if (wsRef) { try { wsRef.close(); } catch {} }
    try {
      const ws = new WebSocket(apiUrl.replace(/^http/, 'ws') + '/ws');
      wsRef = ws;
      ws.onopen = () => set({ wsConnected: true });
      ws.onclose = () => set({ wsConnected: false });
      ws.onerror = () => set({ wsConnected: false });
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.system) set({ systemStats: msg.system });
          if (msg.state) set((s) => ({ reactorState: s.isAwake ? (msg.state.reactor || 'idle') : 'sleep', feed: msg.state.feed?.length ? msg.state.feed : s.feed, training: { ...s.training, ...(msg.state.training || {}) } }));
        } catch {}
      };
    } catch { set({ wsConnected: false }); }
  },
  fetchTraining: async () => {
    const { apiUrl, apiKey } = get();
    if (!apiUrl) return;
    try {
      const r = await fetch(`${apiUrl}/api/training`, { headers: { 'x-jasper-key': apiKey } });
      if (r.ok) { const d = await r.json(); set((s) => ({ training: { ...s.training, ...(d.training || {}), ready_samples: d.ready_samples, verified_samples: d.verified_samples, last_report: d.last_report || {} } })); }
    } catch {}
  },
  curateTraining: async () => {
    const { apiUrl, apiKey, lang } = get();
    if (!apiUrl) return get().addToast('warning', lang === 'ar' ? 'اربط السيرفر من الإعدادات أولاً' : 'Set Server URL in Settings');
    try {
      const r = await fetch(`${apiUrl}/api/training/curate`, { method: 'POST', headers: { 'x-jasper-key': apiKey } });
      const d = await r.json();
      get().addToast('success', lang === 'ar' ? `تم استخراج ${d.added} عينة تدريب!` : `Curated ${d.added} samples!`);
      get().fetchTraining();
    } catch { get().addToast('error', 'Curate failed'); }
  },
  startTraining: async () => {
    const { apiUrl, apiKey, lang } = get();
    if (!apiUrl) return get().addToast('warning', lang === 'ar' ? 'اربط السيرفر من الإعدادات أولاً' : 'Set Server URL in Settings');
    try {
      const r = await fetch(`${apiUrl}/api/training/start`, { method: 'POST', headers: { 'x-jasper-key': apiKey } });
      const d = await r.json();
      if (d.ok) get().triggerMoment('success', lang === 'ar' ? 'بدأ التدريب الذاتي على L40S!' : 'QLoRA Self-Training Started!');
      else get().addToast('warning', d.message || 'Busy');
    } catch { get().triggerMoment('error', 'Failed to start training'); }
  },
  sendChat: async (message, webSearch = false) => {
    const { apiUrl, apiKey, mood, lang } = get();
    set((s) => ({ messages: [...s.messages.slice(-20), { role: 'user', text: message, ts: new Date().toLocaleTimeString().slice(0, 5) }], chatLoading: true, reactorState: 'thinking' }));
    if (!apiUrl) {
      const fb = lang === 'ar' ? 'الوضع المحلي مفعل. اربط رابط السيرفر من الإعدادات لتشغيل L40S لايف!' : 'Local fallback mode. Connect server URL in Settings!';
      set((s) => ({ messages: [...s.messages, { role: 'assistant', text: fb, ts: 'LOCAL' }], chatLoading: false, reactorState: 'idle' }));
      return fb;
    }
    try {
      const r = await fetch(`${apiUrl}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey }, body: JSON.stringify({ message, mood, web_search: webSearch }) });
      const d = await r.json();
      const reply = d.reply || 'No response';
      set((s) => ({ messages: [...s.messages, { role: 'assistant', text: reply, steps: d.steps || [], ts: new Date().toLocaleTimeString().slice(0, 5) }], chatLoading: false, reactorState: 'speaking' }));
      setTimeout(() => set({ reactorState: 'idle' }), 2000);
      return reply;
    } catch {
      const err = lang === 'ar' ? 'تعذر الوصول للسيرفر.' : 'Server unreachable.';
      set((s) => ({ messages: [...s.messages, { role: 'assistant', text: err, ts: 'ERR' }], chatLoading: false, reactorState: 'idle' }));
      return err;
    }
  },
}));
