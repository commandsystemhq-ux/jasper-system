import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useJasperStore, HOLOGRAMS } from '../stores/useJasperStore.js';
import { detectMood } from '../lib/moodEngine.js';

// ─── Live audio level (Web Audio API AnalyserNode) ────────────────────────────
// audioBus.level (0..1) is updated EVERY FRAME while TTS / mic audio flows.
// ArcReactor + Waveform read it via their own rAF loops → zero React re-renders.
export const audioBus = { level: 0 };

// Working TTS voices: ar = local VoiceTut-TTS "Mohammed" (Egyptian, on the L40S
// server), en = Edge. (ar-EG-SalmaNeural is deprecated by Microsoft → 0-byte stream.)
const TTS_VOICES = { ar: 'Mohammed', en: 'en-GB-RyanNeural' };

let audioCtx = null;
let analyser = null;
let freqBuf = null;
let levelRaf = 0;
let levelFrame = 0;
let currentAudio = null; // last TTS <audio> element (cancelled on new speech)

// ─── Half-Duplex Echo Gate ────────────────────────────────────────────────────
// While JASPER is speaking, the mic is muted so he never hears his own voice.
// After TTS ends, the mic stays muted for a 450ms cooldown before restarting.
let activeRec = null;    // current SpeechRecognition instance (set by useVoiceLoop)
let echoGateUntil = 0;   // mic stays muted until this timestamp (ms)

function restartRecAfterGate() {
  const st = useJasperStore.getState();
  if (!st.voiceEnabled || st.voiceState === 'speaking') return;
  if (Date.now() < echoGateUntil) return;
  try { activeRec?.start(); } catch {}
}

function getAnalyser() {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) audioCtx = new Ctx();
  if (!analyser) {
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.72;
    freqBuf = new Uint8Array(analyser.frequencyBinCount);
  }
  return analyser;
}

function startLevelLoop() {
  if (levelRaf || !analyser) return;
  levelFrame = 0;
  const tick = () => {
    if (!analyser) return;
    analyser.getByteFrequencyData(freqBuf);
    let sum = 0;
    for (let i = 0; i < freqBuf.length; i++) sum += freqBuf[i];
    const raw = sum / freqBuf.length / 255;
    audioBus.level = Math.min(1, Math.pow(raw * 1.9, 1.25));
    levelFrame++;
    if (levelFrame % 6 === 0) {
      try { useJasperStore.getState().setAudioLevel(audioBus.level); } catch {}
    }
    levelRaf = requestAnimationFrame(tick);
  };
  levelRaf = requestAnimationFrame(tick);
}

function stopLevelLoop() {
  if (levelRaf) cancelAnimationFrame(levelRaf);
  levelRaf = 0;
  audioBus.level = 0;
  try { useJasperStore.getState().setAudioLevel(0); } catch {}
}

export function playHudTone(type = 'ping') {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx(), osc = ctx.createOscillator(), gain = ctx.createGain();
    osc.connect(gain); gain.connect(ctx.destination);
    const now = ctx.currentTime;
    if (type === 'wake') { osc.frequency.setValueAtTime(320, now); osc.frequency.exponentialRampToValueAtTime(880, now + 0.25); }
    else if (type === 'error') { osc.type = 'sawtooth'; osc.frequency.setValueAtTime(190, now); osc.frequency.exponentialRampToValueAtTime(110, now + 0.3); }
    else { osc.frequency.setValueAtTime(660, now); osc.frequency.exponentialRampToValueAtTime(920, now + 0.1); }
    gain.gain.setValueAtTime(0.05, now); gain.gain.exponentialRampToValueAtTime(0.001, now + 0.3);
    osc.start(now); osc.stop(now + 0.31);
  } catch {}
}

/**
 * speakText — Primary: server TTS (voicetut-tts Egyptian Arabic).
 * Fallback: browser speechSynthesis.
 * Drives the live waveform via voiceState ('speaking' → 'idle').
 */
export async function speakText(text, lang = 'ar') {
  if (!text || text.length < 2) return;
  const store = useJasperStore.getState();
  store.setVoiceState('speaking');

  // Half-Duplex Echo Gate: mute the mic while JASPER speaks (no self-echo).
  echoGateUntil = Date.now() + 450;
  try { activeRec?.stop(); } catch {}

  const { apiUrl, apiKey } = store;

  // Cancel any previous TTS so lines never overlap.
  if (currentAudio) { try { currentAudio.pause(); currentAudio = null; } catch {} }

  const finish = () => {
    clearTimeout(safety);
    useJasperStore.getState().setVoiceState('idle');
    // Half-Duplex Echo Gate: 450ms cooldown, then the mic wakes up again.
    echoGateUntil = Date.now() + 450;
    setTimeout(restartRecAfterGate, 460);
  };
  // Safety watchdog: voiceState must NEVER hang on 'speaking' (blocked autoplay,
  // stalled <audio> with no sink, dead speechSynthesis utterance, hanging TTS fetch).
  // Only skipped when the TTS element is GENUINELY progressing (currentTime > 1s).
  const safety = setTimeout(() => {
    const a = currentAudio;
    const ttsAlive = !!(a && !a.paused && !a.ended && (a.currentTime || 0) > 1);
    if (ttsAlive) return; // really playing → onended will finish it
    if (a) { try { a.pause(); } catch {} }
    try { if (typeof window !== 'undefined' && window.speechSynthesis) window.speechSynthesis.cancel(); } catch {}
    stopLevelLoop();
    useJasperStore.getState().setVoiceState('idle');
    echoGateUntil = Date.now() + 450;
    setTimeout(restartRecAfterGate, 460);
  }, 25000);

  // Try server TTS first (natural Egyptian voice)
  if (apiUrl) {
    try {
      const res = await fetch(`${apiUrl}/api/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ text: text.slice(0, 500), lang, voice: TTS_VOICES[lang] || TTS_VOICES.ar }),
      });
      if (res.ok) {
        const blob = await res.blob();
        if (blob.size > 0) {
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          currentAudio = audio;
          // Route TTS through the AnalyserNode → live audioLevel drives the Arc Reactor.
          // Only route if the context is RUNNING (a suspended context would mute the TTS).
          const an = getAnalyser();
          if (an) {
            try {
              await audioCtx.resume().catch(() => {});
              if (audioCtx.state === 'running') {
                const src = audioCtx.createMediaElementSource(audio);
                src.connect(an);
                an.connect(audioCtx.destination);
                startLevelLoop();
              }
            } catch {}
          }
          const cleanupAudio = () => {
            URL.revokeObjectURL(url);
            if (currentAudio === audio) currentAudio = null;
            stopLevelLoop();
            finish();
          };
          audio.onended = cleanupAudio;
          audio.play().catch(cleanupAudio); // autoplay blocked → never stuck on "speaking"
          return;
        }
      }
    } catch { /* fall through to browser */ }
  }

  // Fallback: browser speechSynthesis
  if (typeof window === 'undefined' || !window.speechSynthesis) { finish(); return; }
  try {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    u.lang = lang === 'en' ? 'en-GB' : 'ar-EG';
    const match = voices.find((v) => v.lang.includes(lang === 'en' ? 'en-GB' : 'ar'));
    if (match) u.voice = match;
    u.onend = finish;
    u.onerror = finish;
    window.speechSynthesis.speak(u);
  } catch { finish(); }
}

// ─── Hologram open/close detection (voice-triggered, read-only windows) ───────
const OPEN_PATTERNS = [
  { id: 'workshop',    ar: ['افتح الورشة', 'الورشة', 'ورشة', 'هولوغرام', 'الورشة الهولوغرام'], en: ['open the workshop', 'workshop', 'hologram'] },
  { id: 'memory',      ar: ['وريني الذاكرة', 'الذاكرة', 'خزنة الذاكرة', 'ذكريات'],           en: ['show me the memory', 'memory', 'memory vault'] },
  { id: 'security',    ar: ['أخبار الأمان', 'الأمان', 'مصفوفة الأمان', 'حالة الأمان'],         en: ['security news', 'security', 'security matrix'] },
  { id: 'training',    ar: ['التدريب', 'التدريب الذاتي', 'حالة التدريب'],                       en: ['training', 'self training', 'training status'] },
  { id: 'swarm',       ar: ['السرب', 'تحكم السرب', 'حالة السرب'],                                en: ['swarm', 'swarm control', 'swarm status'] },
  { id: 'engineering', ar: ['مختبر الهندسة', 'الهندسة', 'مختبر'],                                en: ['engineering lab', 'engineering', 'lab'] },
  { id: 'skills',      ar: ['المهارات', 'ساحة المهارات', 'حالة المهارات'],                      en: ['skills', 'skill forge', 'skills status'] },
];

const CLOSE_PATTERNS = {
  ar: ['اقفل', 'اقفل النافذة', 'اقفلها', 'اغلق', 'اقفل الورشة', 'اقفل الذاكرة', 'اقفل الأمان', 'ارجع', 'ارجع للوحة', 'العودة', 'إغلاق'],
  en: ['close', 'close the window', 'close it', 'go back', 'back to home', 'back', 'dismiss'],
};

function detectHologramOpen(text) {
  const l = text.toLowerCase();
  for (const p of OPEN_PATTERNS) {
    if (p.ar.some((k) => l.includes(k)) || p.en.some((k) => l.includes(k))) return p.id;
  }
  return null;
}

function detectHologramClose(text) {
  const l = text.toLowerCase();
  return CLOSE_PATTERNS.ar.some((k) => l.includes(k)) || CLOSE_PATTERNS.en.some((k) => l.includes(k));
}

// ─── Living Consciousness: ZERO hardcoded replies ─────────────────────────────
// Ask the server brain (think=False, <1s) for ONE spontaneous line for the moment.
// Returns null when the server is unreachable → the caller keeps a tiny fallback.
export async function reactLine(event, context = '', mood = 'friend', lang = 'ar') {
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) return null;
  try {
    const r = await fetch(`${apiUrl}/api/react`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
      body: JSON.stringify({ event, context, mood, lang }),
    });
    if (!r.ok) return null;
    const d = await r.json();
    return d.text || null;
  } catch { return null; }
}

/** Improvise the line, then speak it. Canned fallback ONLY when the server is down. */
export async function speakReact(event, context, fallback, lang = 'ar') {
  const { mood } = useJasperStore.getState();
  const text = (await reactLine(event, context, mood, lang)) || fallback;
  await speakText(text, lang);
  return text;
}

// ─── Wake Response ──────────────────────────────────────────────────────────────
async function wakeResponse(lang) {
  playHudTone('wake');
  await speakReact('wake', '', lang === 'ar' ? 'نعم يا أستاذ يوسف؟' : 'Yes, sir?', lang);
}

// ─── Smart wake-up briefing (GET /api/briefing) ────────────────────────────────
// Two clear Egyptian lines: L40S temp + VRAM, last git commit, last training.
let lastBriefingTs = 0;

export async function fetchBriefing() {
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) return null;
  try {
    const r = await fetch(`${apiUrl}/api/briefing`, { headers: { 'x-jasper-key': apiKey } });
    if (!r.ok) return null;
    const d = await r.json();
    return d && d.ok ? d : null;
  } catch { return null; }
}

export function briefingLines(data, lang) {
  const gpu = data?.gpu || {};
  const temp = gpu.temp_c != null ? `${Math.round(gpu.temp_c)}` : null;
  const vram = gpu.vram_used_mb != null ? `${Math.round(gpu.vram_used_mb / 1024)}` : null;
  const commit = data?.last_commit?.subject ? String(data.last_commit.subject).slice(0, 48) : null;
  const train = data?.last_training || {};
  const hasTrain = Object.keys(train).length > 0;
  const loss = train.final_loss != null ? ` (loss ${Number(train.final_loss).toFixed(2)})` : '';

  if (lang === 'en') {
    return [
      `Good morning, sir! The L40S is at ${temp ?? 'steady'} degrees with ${vram ?? 'stable'} GB of VRAM in use${commit ? `, and the last commit was "${commit}"` : ''}.`,
      hasTrain ? `The last training run finished successfully${loss} — all systems are ready.` : 'No new training report yet — all systems are ready.',
    ];
  }
  return [
    `صباح النور يا يوسف! الـ L40S حرارتها ${temp ?? 'مستقرة'} درجة${vram ? ` والذاكرة مستخدمة ${vram} جيجا` : ''}${commit ? `، وآخر كوميّت كان "${commit}"` : ''}.`,
    hasTrain ? `وأخر تدريب خلص بنجاح${loss} — كل الأنظمة جاهزة يا أستاذ.` : 'ومفيش تقرير تدريب جديد لسه — كل الأنظمة جاهزة يا أستاذ.',
  ];
}

/**
 * Fetch + speak + return the morning briefing lines.
 * Deduped: never speaks twice within 60s (wake sequence + routine + voice can all fire).
 */
export async function runMorningBriefing({ speak = true } = {}) {
  const { lang } = useJasperStore.getState();
  const data = await fetchBriefing();
  const lines = data
    ? briefingLines(data, lang)
    : [lang === 'ar' ? 'صباح النور يا يوسف، كل الأنظمة جاهزة.' : 'Good morning, sir. All systems ready.'];
  if (speak && Date.now() - lastBriefingTs > 60000) {
    lastBriefingTs = Date.now();
    speakText(lines.join(' '), lang);
  }
  return lines;
}

// ─── Voice Loop Hook ────────────────────────────────────────────────────────────
export function useVoiceLoop() {
  const navigate = useNavigate();
  const { voiceEnabled, lang, setAwake, setRoutineModal, sendChat, addToast, setVoiceEnabled, openHologram, closeHologram, autoMood } = useJasperStore();
  const recRef = useRef(null);

  useEffect(() => {
    if (!voiceEnabled) { try { recRef.current?.stop(); } catch {} useJasperStore.getState().setVoiceState('idle'); return; }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { addToast('warning', 'Web Speech API unavailable'); setVoiceEnabled(false); return; }
    const rec = new SR();
    rec.continuous = true; rec.interimResults = false; rec.lang = lang === 'ar' ? 'ar-EG' : 'en-US';
    activeRec = rec;

    // Mic is live → the waveform shows "listening"
    useJasperStore.getState().setVoiceState('listening');

    // Chrome auto-stops recognition; restart it unless we're mid-speech (Half-Duplex).
    rec.onend = () => {
      const st = useJasperStore.getState();
      if (st.voiceEnabled && st.voiceState !== 'speaking' && Date.now() >= echoGateUntil) {
        try { rec.start(); } catch {}
      }
    };

    rec.onresult = async (ev) => {
      if (Date.now() < echoGateUntil) return; // Half-Duplex Echo Gate: ignore stale results
      const txt = ev.results[ev.results.length - 1][0].transcript.trim();
      const l = txt.toLowerCase();
      addToast('info', txt);

      // ─── 1. Wake word detection ─────────────────────────────────────────
      const wakeWords = ['جاسبر', 'jasper', 'جاسبر يا', 'hey jasper'];
      if (wakeWords.some((w) => l.includes(w))) {
        const { isAwake } = useJasperStore.getState();
        if (!isAwake) {
          setAwake(true);
          await wakeResponse(lang);
        } else {
          playHudTone('wake');
        }
        return;
      }

      // ─── 2. Hidden-camera vision control (voice, no mouse) ──────────────
      const VISION_ON = ['افتح الكاميرا', 'شغل الكاميرا', 'شغل الرؤية', 'افتح الرؤية', 'enable vision', 'camera on'];
      const VISION_OFF = ['اقفل الكاميرا', 'وقف الكاميرا', 'وقف الرؤية', 'اقفل الرؤية', 'disable vision', 'camera off'];
      if (VISION_ON.some((k) => l.includes(k))) {
        useJasperStore.getState().setVisionActive(true);
        playHudTone('ping');
        speakReact('vision_on', '', lang === 'ar' ? 'الرؤية نشطة.' : 'Vision active.', lang);
        return;
      }
      if (VISION_OFF.some((k) => l.includes(k))) {
        useJasperStore.getState().setVisionActive(false);
        playHudTone('ping');
        speakReact('vision_off', '', lang === 'ar' ? 'تم قفل الكاميرا.' : 'Camera locked.', lang);
        return;
      }

      // ─── 3. Close hologram (voice) ──────────────────────────────────────
      if (detectHologramClose(txt)) {
        const { activeOverlay } = useJasperStore.getState();
        if (activeOverlay) {
          closeHologram();
          playHudTone('ping');
          speakReact('hologram_close', '', lang === 'ar' ? 'تم الإغلاق.' : 'Closed.', lang);
        } else {
          navigate('/');
        }
        return;
      }

      // ─── 3. Open hologram (voice-triggered, read-only) ──────────────────
      const holo = detectHologramOpen(txt);
      if (holo) {
        openHologram(holo);
        playHudTone('ping');
        speakReact('hologram_open', HOLOGRAMS[holo].label[lang === 'ar' ? 'ar' : 'en'],
          lang === 'ar' ? `فتح ${HOLOGRAMS[holo].label.ar}.` : `Opened ${HOLOGRAMS[holo].label.en}.`, lang);
        return;
      }

      // ─── 4. Auto-Mood (analyze words + tone) ────────────────────────────
      const mood = detectMood(txt, lang);
      if (mood) {
        autoMood(txt);
        playHudTone('ping');
        return;
      }

      // ─── 5. Routine commands ────────────────────────────────────────────
      if (l.includes('صباح الخير') || l.includes('good morning')) {
        playHudTone('wake'); setAwake(true); setRoutineModal('morning');
        runMorningBriefing({ speak: true }); // speaks the 2 Egyptian briefing lines
      }
      else if (l.includes('نام') || l.includes('sleep')) {
        setRoutineModal('evening'); setAwake(false);
        speakReact('goodnight', '', lang === 'ar' ? 'تصبح على خير.' : 'Good night, sir.', lang);
      }
      // ─── 6. Fallback: LLM chat (also runs Auto-Mood inside sendChat) ────
      else {
        const rep = await sendChat(txt);
        speakText(rep.slice(0, 160), lang);
      }
    };

    try { rec.start(); recRef.current = rec; } catch {}

    // Feed the mic into the AnalyserNode (NOT connected to destination → zero
    // feedback) so the Arc Reactor pulses with real voice frequencies.
    let micStream = null;
    (async () => {
      try {
        micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const an = getAnalyser();
        if (an && audioCtx) {
          if (audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
          audioCtx.createMediaStreamSource(micStream).connect(an);
          startLevelLoop();
        }
      } catch {}
    })();

    return () => {
      try { rec.stop(); } catch {}
      if (activeRec === rec) activeRec = null;
      if (micStream) micStream.getTracks().forEach((t) => t.stop());
      stopLevelLoop();
      useJasperStore.getState().setVoiceState('idle');
    };
  }, [voiceEnabled, lang]);
}
