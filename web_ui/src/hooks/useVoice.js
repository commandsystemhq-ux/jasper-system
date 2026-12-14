/**
 * J.A.S.P.E.R. Voice Engine — FULL-DUPLEX with instant Barge-In.
 *
 * ── Mic (Youssef) ─────────────────────────────────────────────────────────
 * getUserMedia({ echoCancellation, noiseSuppression, autoGainControl })
 *   + VAD via AnalyserNode (speech / silence detection, adaptive noise floor)
 *   + MediaRecorder ring-buffer (last ~8s) → real audio chunks to the server.
 *
 *   • JASPER silent  → Youssef finishes a sentence (~650ms silence) →
 *     POST /api/stt (faster-whisper + voiceprint). voice_rejected → silent.
 *   • JASPER speaking + Youssef enrolled → speech ~700ms →
 *     POST /api/voice/check_speaker (Resemblyzer only, ~30ms):
 *       verified=true  → BARGE-IN: stopSpeaking() instantly, keep listening.
 *       verified=false → stranger/echo: silently ignored, JASPER keeps talking.
 *   • JASPER speaking + NOT enrolled → safe HALF-DUPLEX (mic ignored).
 *
 * ── TTS (JASPER) ──────────────────────────────────────────────────────────
 * Server Chatterbox TTS (Mohammed) → <audio> with live level → Arc Reactor.
 * stopSpeaking() = instant Barge-In kill switch.
 */
import { useEffect } from 'react';
import { useJasperStore, HOLOGRAMS } from '../stores/useJasperStore.js';
import { detectMood } from '../lib/moodEngine.js';
import { registerVoiceBridge } from './voiceBridge.js';
import { playHudTone } from '../lib/hudTone.js';

export { playHudTone }; // re-export: existing importers keep working

export const audioBus = { level: 0 };
const TTS_VOICES = { ar: 'Mohammed', en: 'en-GB-RyanNeural' };

let audioCtx = null;
let analyser = null;
let freqBuf = null;
let levelRaf = 0;
let levelFrame = 0;
let currentAudio = null;
let currentCleanup = null;   // cleanup fn of the active TTS (revoke URL + finish)
let echoGateUntil = 0;       // half-duplex safety: ignore mic tail right after TTS

// ── Full-duplex mic engine state ────────────────────────────────────────────
let micStream = null;
let micAnalyser = null;
let micTimeBuf = null;
let mediaRec = null;
let recChunks = [];          // ring buffer: {ts, blob}
let recActive = false;
let speechStartTs = 0;       // when the current utterance started (0 = none)
let lastSpeechTs = 0;
let bargeChecked = false;    // check_speaker already fired for this utterance
let vadTimer = null;
let utteranceBusy = false;
let noiseFloor = 0.004;

const SPEECH_THRESHOLD_MIN = 0.012;
const END_OF_UTTERANCE_MS = 650;   // silence that ends a sentence
const BARGE_IN_SPEECH_MS = 700;    // speech duration that triggers a barge-in check
const RING_MAX_MS = 8000;          // keep the last 8s of mic audio

// ─── Web Audio (TTS level → Arc Reactor) ────────────────────────────────────
function getAnalyser() {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) audioCtx = new Ctx();
  if (!analyser) {
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.75;
    freqBuf = new Uint8Array(analyser.frequencyBinCount);
  }
  return analyser;
}

function startLevelLoop() {
  if (levelRaf) return;
  const loop = () => {
    levelRaf = requestAnimationFrame(loop);
    if (!analyser) return;
    analyser.getByteFrequencyData(freqBuf);
    let sum = 0;
    for (let i = 0; i < freqBuf.length; i++) sum += freqBuf[i];
    const avg = sum / freqBuf.length / 255;
    audioBus.level = Math.min(1, avg * 2.2);
    if (++levelFrame % 3 === 0) {
      const st = useJasperStore.getState();
      if (st && typeof st.setAudioLevel === 'function') st.setAudioLevel(audioBus.level);
    }
  };
  loop();
}

function stopLevelLoop() {
  if (levelRaf) { cancelAnimationFrame(levelRaf); levelRaf = 0; }
  audioBus.level = 0;
  const st = useJasperStore.getState();
  if (st && typeof st.setAudioLevel === 'function') st.setAudioLevel(0);
}

// ─── HUD tones (Web Audio) — implementation lives in lib/hudTone.js ────────

// ─── TTS: server Chatterbox (Mohammed) → <audio> ────────────────────────────
/**
 * Inhale Pulse — 150ms BEFORE the voice comes out the reactor contracts to
 * scale 0.92, then springs back with a glow as the audio starts. The typewriter
 * line starts EXACTLY when the audio is live (voiceLive flag).
 */
function inhalePulse() {
  const s = useJasperStore.getState();
  s.setInhale(true);
  setTimeout(() => useJasperStore.getState().setInhale(false), 150);
}
function voiceLiveOn() { useJasperStore.getState().setVoiceLive(true); }
function voiceLiveOff() {
  const s = useJasperStore.getState();
  s.setVoiceLive(false);
  s.setVoiceState('idle');
  s.setLiveLine('');
}

export async function speakText(text, lang = 'ar') {
  if (!text) return;
  const { apiUrl, apiKey } = useJasperStore.getState();
  useJasperStore.getState().setVoiceState('speaking');
  useJasperStore.getState().setLiveLine(text);
  if (apiUrl) {
    try {
      const res = await fetch(`${apiUrl}/api/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ text, lang }),
      });
      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        currentAudio = audio;
        const an = getAnalyser();
        if (audioCtx) {
          if (audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
          const src = audioCtx.createMediaElementSource(audio);
          if (an) src.connect(an);
          src.connect(audioCtx.destination);
          startLevelLoop();
        }
        const finish = () => {
          URL.revokeObjectURL(url);
          if (currentAudio === audio) currentAudio = null;
          if (currentCleanup === cleanup) currentCleanup = null;
          stopLevelLoop();
          voiceLiveOff();
          echoGateUntil = Date.now() + 450; // half-duplex tail safety
        };
        const cleanup = () => { try { audio.pause(); } catch {} finish(); };
        currentCleanup = cleanup;
        audio.onended = finish;
        inhalePulse(); // inhale: 150ms contraction right before the voice
        voiceLiveOn(); // typewriter starts with the live audio
        await audio.play();
        return;
      }
    } catch {}
  }
  // Browser fallback
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === 'ar' ? 'ar-EG' : 'en-GB';
    u.rate = 1.05;
    u.onend = () => {
      if (currentCleanup === cleanup) currentCleanup = null;
      voiceLiveOff();
      echoGateUntil = Date.now() + 450;
    };
    const cleanup = () => { try { window.speechSynthesis.cancel(); } catch {} };
    currentCleanup = cleanup;
    inhalePulse();
    voiceLiveOn();
    window.speechSynthesis.speak(u);
  }
}

/**
 * stopSpeaking — the BARGE-IN kill switch.
 * Instantly silences JASPER (server TTS or browser fallback).
 */
export function stopSpeaking() {
  const cl = currentCleanup;
  currentCleanup = null;
  if (cl) { try { cl(); } catch {} }
  if (currentAudio) { try { currentAudio.pause(); } catch {} currentAudio = null; }
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    try { window.speechSynthesis.cancel(); } catch {}
  }
  stopLevelLoop();
  useJasperStore.getState().setVoiceState('listening');
  echoGateUntil = Date.now() + 250;
}

// ─── Mic VAD (AnalyserNode on the mic stream) ───────────────────────────────
function getMicAnalyser() {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) audioCtx = new Ctx();
  if (!micAnalyser) {
    micAnalyser = audioCtx.createAnalyser();
    micAnalyser.fftSize = 1024;
    micTimeBuf = new Float32Array(micAnalyser.fftSize);
  }
  return micAnalyser;
}

function micRms() {
  const an = micAnalyser;
  if (!an || !micTimeBuf) return 0;
  an.getFloatTimeDomainData(micTimeBuf);
  let sum = 0;
  for (let i = 0; i < micTimeBuf.length; i++) sum += micTimeBuf[i] * micTimeBuf[i];
  return Math.sqrt(sum / micTimeBuf.length);
}

function updateNoiseFloor(rms) {
  noiseFloor = noiseFloor * 0.95 + rms * 0.05;
}
function speechThreshold() {
  return Math.max(SPEECH_THRESHOLD_MIN, noiseFloor * 4);
}

// ─── MediaRecorder ring-buffer ──────────────────────────────────────────────
function startMicCapture() {
  if (recActive || !micStream || typeof MediaRecorder === 'undefined') return;
  const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : 'audio/webm';
  try {
    mediaRec = new MediaRecorder(micStream, { mimeType: mime, audioBitsPerSecond: 48000 });
  } catch {
    mediaRec = new MediaRecorder(micStream);
  }
  recChunks = [];
  mediaRec.ondataavailable = (e) => {
    if (e.data && e.data.size > 0) {
      recChunks.push({ ts: Date.now(), blob: e.data });
      const cutoff = Date.now() - RING_MAX_MS;
      while (recChunks.length && recChunks[0].ts < cutoff) recChunks.shift();
    }
  };
  mediaRec.start(250); // 250ms slices → fine-grained ring buffer
  recActive = true;
}

function stopMicCapture() {
  if (mediaRec && recActive) {
    try {
      mediaRec.ondataavailable = null;
      mediaRec.onstop = null;
      if (mediaRec.state !== 'inactive') mediaRec.stop();
    } catch {}
  }
  mediaRec = null;
  recActive = false;
  recChunks = [];
}

function grabAudioSince(ts) {
  if (!recChunks.length) return null;
  const parts = recChunks.filter((c) => c.ts >= ts);
  if (!parts.length) return null;
  return new Blob(parts.map((c) => c.blob), { type: 'audio/webm' });
}

function blobToB64(blob) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result).split(',')[1]);
    fr.onerror = reject;
    fr.readAsDataURL(blob);
  });
}

function jasperSpeaking() {
  return !!(currentAudio && !currentAudio.paused && !currentAudio.ended);
}

// ─── Barge-In: fast speaker check while JASPER speaks ───────────────────────
async function handleBargeInCheck() {
  const st = useJasperStore.getState();
  const { apiUrl, apiKey } = st;
  if (!apiUrl) return;
  try {
    const blob = grabAudioSince(Date.now() - 1600); // last ~1.6s of speech
    if (!blob || blob.size < 4000) return;
    const res = await fetch(`${apiUrl}/api/voice/check_speaker`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
      body: JSON.stringify({ audio_b64: await blobToB64(blob) }),
    });
    if (!res.ok) return;
    const d = await res.json();
    if (d.verified) {
      // ── BARGE-IN: it's Youssef → stop JASPER INSTANTLY, keep listening ──
      stopSpeaking();
      playHudTone('wake');
      // Youssef keeps talking → end-of-utterance will send the full sentence to /api/stt
    }
    // verified=false → stranger or echo: silently ignored, JASPER keeps talking.
  } catch {}
}

// ─── End of utterance → /api/stt → command dispatch ─────────────────────────
async function handleUtteranceEnd(startTs) {
  if (utteranceBusy) return;
  utteranceBusy = true;
  try {
    const st = useJasperStore.getState();
    const { apiUrl, apiKey } = st;
    if (!apiUrl) { st.setVoiceState('listening'); return; }
    const blob = grabAudioSince(startTs - 250);
    if (!blob || blob.size < 6000) { st.setVoiceState('listening'); return; } // too short
    useJasperStore.getState().setVoiceState('thinking');
    const res = await fetch(`${apiUrl}/api/stt`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
      body: JSON.stringify({ audio_b64: await blobToB64(blob), auto_enroll: false }),
    });
    if (!res.ok) { useJasperStore.getState().setVoiceState('listening'); return; }
    const d = await res.json();
    if (!d.ok) {
      // voice_rejected / echo_gate → silently ignored (no toast, no noise)
      useJasperStore.getState().setVoiceState('listening');
      return;
    }
    const txt = (d.text || '').trim();
    if (!txt) { useJasperStore.getState().setVoiceState('listening'); return; }
    useJasperStore.getState().addToast('info', txt);
    await dispatchVoiceCommand(txt); // manages its own voiceState
  } catch {
    useJasperStore.getState().setVoiceState('listening');
  } finally {
    utteranceBusy = false;
  }
}

// ─── VAD loop (20Hz) ────────────────────────────────────────────────────────
let prevRms = 0;
let lastClapTs = 0;
function vadTick() {
  const st = useJasperStore.getState();
  if (!st.voiceEnabled || !micStream) return;
  const now = Date.now();
  if (now < echoGateUntil) return; // TTS tail cooldown (half-duplex safety)

  const rms = micRms();
  const speaking = rms > speechThreshold();

  // ── Clap (صفقة اليد): a sharp, loud transient → pre-wake beam / arms a response ──
  if (rms > 0.26 && rms - prevRms > 0.1 && now - lastClapTs > 1500) {
    lastClapTs = now;
    try { useJasperStore.getState().triggerClap(); } catch {}
  }
  prevRms = rms;

  if (speaking) {
    lastSpeechTs = now;
    if (!speechStartTs) { speechStartTs = now; bargeChecked = false; }
  } else {
    updateNoiseFloor(rms);
  }

  if (jasperSpeaking()) {
    // ── JASPER is talking ──
    if (st.voiceEnrolled === true && speaking && !bargeChecked &&
        (now - speechStartTs) >= BARGE_IN_SPEECH_MS) {
      bargeChecked = true;
      handleBargeInCheck();
    }
    // voiceEnrolled !== true → HALF-DUPLEX: mic ignored, JASPER keeps talking.
  } else if (speechStartTs && (now - lastSpeechTs) >= END_OF_UTTERANCE_MS) {
    // ── JASPER silent + Youssef finished his sentence ──
    const start = speechStartTs;
    speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
    handleUtteranceEnd(start);
  }
}

function startVadLoop() {
  if (vadTimer) return;
  vadTimer = setInterval(vadTick, 50);
}
function stopVadLoop() {
  if (vadTimer) { clearInterval(vadTimer); vadTimer = null; }
}

// ─── Voice command dispatch (same rules as before, now async) ───────────────
const WAKE_WORDS = ['جارفيس', 'يا جارفيس', 'jarvis', 'جاسبر', 'jasper', 'يلا نبدأ', 'يلا نبدا', 'نبدأ'];

async function dispatchVoiceCommand(txt) {
  const st = useJasperStore.getState();
  const { lang, setRoutineModal, sendChat, openHologram, closeHologram, autoMood } = st;
  const l = txt.toLowerCase();

  // ── Gaze-awareness gate (وعي النظر) ──────────────────────────────────────
  //  • Face FACING the camera  → respond immediately, no wake word needed.
  //  • Face NOT facing         → only a hand clap (within 4s) or "يا جاسبر"
  //    / "يلا نبدأ" gets through. Everything else is silently ignored.
  const isWake = WAKE_WORDS.some((w) => l.includes(w));
  const facing = st.gazeFacing;
  const clapArmed = Date.now() - st.clapArmedAt < 4000;
  const canRespond = facing || isWake || clapArmed;

  if (!st.isAwake) {
    // Deep sleep: only the wake triggers break the silence.
    if (isWake) { st.triggerWake('voice'); return; }
    if (facing) { st.triggerWake('gaze'); return; }
    if (clapArmed) { st.triggerWake('clap'); return; }
    return; // silently ignored — the dot keeps breathing
  }
  if (!canRespond) return; // not facing + no wake word + no clap → ignored

  // 1. Wake word (already awake → just a ping)
  if (isWake) {
    playHudTone('wake');
    return;
  }
  // 2. Vision (hidden camera + gestures)
  if (l.includes('شغّل الرؤية') || l.includes('vision on') || l.includes('كاميرا')) {
    st.setVisionActive(true);
    playHudTone('ping');
    await speakReact('vision_on', '', lang === 'ar' ? 'الرؤية مفعّلة' : 'Vision enabled');
    return;
  }
  if (l.includes('أوقف الرؤية') || l.includes('vision off')) {
    st.setVisionActive(false);
    playHudTone('ping');
    await speakReact('vision_off', '', lang === 'ar' ? 'الرؤية متوقفة' : 'Vision stopped');
    return;
  }
  // 3. Close hologram
  if (detectHologramClose(txt)) {
    if (st.activeOverlay) {
      closeHologram();
      playHudTone('ping');
      await speakReact('hologram_close', '', lang === 'ar' ? 'تم الإغلاق' : 'Closed');
    } else {
      window.location.hash = '#/';
    }
    return;
  }
  // 4. Open hologram
  const holo = detectHologramOpen(txt);
  if (holo) {
    openHologram(holo);
    playHudTone('ping');
    await speakReact('hologram_open', '', lang === 'ar' ? `فتح ${HOLOGRAMS[holo].label.ar}` : `Opened ${HOLOGRAMS[holo].label.en}`);
    return;
  }
  // 5. Auto mood
  const mood = detectMood(txt, lang);
  if (mood) {
    autoMood(txt);
    playHudTone('ping');
    return;
  }
  // 6. Routines
  if (l.includes('صباح الخير') || l.includes('good morning')) {
    setRoutineModal('morning');
    playHudTone('ping');
    return;
  }
  if (l.includes('نام') || l.includes('sleep')) {
    await speakReact('sleep', '', lang === 'ar' ? 'نوم طارئ' : 'Emergency sleep');
    st.triggerSleep();
    return;
  }
  // 7. Fallback → LLM chat
  const rep = await sendChat(txt);
  speakText(rep.slice(0, 160), lang);
}

function detectHologramOpen(txt) {
  const l = txt.toLowerCase();
  for (const [id, meta] of Object.entries(HOLOGRAMS)) {
    const ar = meta.label.ar.toLowerCase();
    const en = meta.label.en.toLowerCase();
    const shortAr = ar.replace('ورشة ', '').replace('هولوغرام ', '').replace('مصفوفة ', '').replace('خزنة ', '');
    if (l.includes(ar) || l.includes(en) || (shortAr.length > 3 && l.includes(shortAr))) return id;
  }
  return null;
}
function detectHologramClose(txt) {
  const l = txt.toLowerCase();
  return l.includes('اقفل') || l.includes('أغلق') || l.includes('اقفل الهولوغرام') ||
         l.includes('close') || l.includes('close the hologram') || l.includes('اخرج');
}

// ─── React lines (short spoken confirmations) ───────────────────────────────
export function reactLine(kind, lang = 'ar') {
  const lines = {
    hologram_open:  { ar: 'فتح الهولوغرام', en: 'Hologram open' },
    hologram_close: { ar: 'تم الإغلاق', en: 'Closed' },
    vision_on:      { ar: 'الرؤية مفعّلة', en: 'Vision enabled' },
    vision_off:     { ar: 'الرؤية متوقفة', en: 'Vision stopped' },
    sleep:          { ar: 'نوم طارئ', en: 'Emergency sleep' },
  };
  return (lines[kind] && lines[kind][lang]) || (lines[kind] && lines[kind].ar) || '';
}

export async function speakReact(kind, text, lang = 'ar') {
  const line = text || reactLine(kind, lang);
  if (line) await speakText(line, lang);
}

// ─── Morning briefing (server-driven) ───────────────────────────────────────
export async function fetchBriefing(lang = 'ar') {
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) return null;
  try {
    const res = await fetch(`${apiUrl}/api/briefing`, { headers: { 'x-jasper-key': apiKey } });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export function briefingLines(b, lang = 'ar') {
  if (!b) return [];
  const ar = lang === 'ar';
  const out = [];
  if (b.system && b.system.status) out.push(ar ? `النظام ${b.system.status}، كل الأنظمة مستقرة.` : `System ${b.system.status}, all stable.`);
  if (b.system && b.system.gpu) out.push(ar ? `الـ GPU: ${b.system.gpu.name}، ${b.system.gpu.temp_c ?? '-'} درجة.` : `GPU: ${b.system.gpu.name}, ${b.system.gpu.temp_c ?? '-'}C.`);
  if (b.jobs && b.jobs.running > 0) out.push(ar ? `عندي ${b.jobs.running} مهمة شغالة في الخلفية.` : `${b.jobs.running} job(s) running in the background.`);
  if (b.memory && b.memory.recent && b.memory.recent.length) out.push(ar ? `آخر حاجة حفظتها: ${b.memory.recent[0].text}` : `Last memory: ${b.memory.recent[0].text}`);
  if (b.security && b.security.last_scan) out.push(ar ? `آخر فحص أمان: ${b.security.last_scan}.` : `Last security scan: ${b.security.last_scan}.`);
  if (!out.length) out.push(ar ? 'كل حاجة تمام يا يوسف، جاهز لأي أمر.' : 'All clear, Youssef. Ready for orders.');
  return out;
}

export async function runMorningBriefing() {
  const { lang } = useJasperStore.getState();
  const b = await fetchBriefing(lang);
  const lines = briefingLines(b, lang);
  for (const line of lines) {
    await speakText(line, lang);
    await new Promise((r) => setTimeout(r, 350));
  }
}

// ─── Voiceprint enrollment (4s capsule in CommandCenter) ────────────────────
/**
 * Record `seconds` of Youssef's voice and enroll it via POST /api/voice/enroll.
 * Throws with a readable message on failure (silence rejected, server error…).
 */
export async function enrollVoiceprint({ seconds = 4, onProgress } = {}) {
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) throw new Error('no server url');
  if (typeof MediaRecorder === 'undefined' || !navigator.mediaDevices) throw new Error('recording unavailable');
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : 'audio/webm';
  let rec;
  try {
    rec = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 48000 });
  } catch {
    rec = new MediaRecorder(stream);
  }
  const chunks = [];
  rec.ondataavailable = (e) => { if (e.data && e.data.size > 0) chunks.push(e.data); };
  const started = new Promise((r) => { rec.onstart = r; });
  rec.start(250);
  await started;
  const t0 = Date.now();
  await new Promise((resolve) => {
    const iv = setInterval(() => {
      const p = Math.min(1, (Date.now() - t0) / (seconds * 1000));
      if (onProgress) onProgress(p);
      if (p >= 1) { clearInterval(iv); resolve(); }
    }, 100);
  });
  const stopped = new Promise((r) => { rec.onstop = r; });
  rec.stop();
  await stopped;
  stream.getTracks().forEach((t) => t.stop());
  const blob = new Blob(chunks, { type: mime });
  if (blob.size < 10000) throw new Error('recording too short — speak clearly');
  const res = await fetch(`${apiUrl}/api/voice/enroll`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
    body: JSON.stringify({ audio_b64: await blobToB64(blob) }),
  });
  const d = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(d.detail || `enroll failed (${res.status})`);
  return d;
}

// ─── The hook: mic lifecycle (Full-Duplex) ──────────────────────────────────
export function useVoiceLoop() {
  const { voiceEnabled, lang, setVoiceEnabled, addToast } = useJasperStore();

  useEffect(() => {
    if (!voiceEnabled) {
      stopMicCapture();
      stopVadLoop();
      speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
      useJasperStore.getState().setVoiceState('idle');
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        micStream = stream;
        // Route the mic → shared analyser (waveform) + dedicated VAD analyser.
        const an = getAnalyser();
        const man = getMicAnalyser();
        if (audioCtx) {
          if (audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
          const src = audioCtx.createMediaStreamSource(stream);
          if (an) src.connect(an);
          if (man) src.connect(man);
          startLevelLoop();
        }
        startMicCapture();
        startVadLoop();
        useJasperStore.getState().setVoiceState('listening');
      } catch {
        addToast('warning', lang === 'ar' ? 'المايك غير متاح' : 'Mic unavailable');
        useJasperStore.getState().setVoiceEnabled(false);
      }
    })();

    return () => {
      cancelled = true;
      stopMicCapture();
      stopVadLoop();
      if (micStream) { micStream.getTracks().forEach((t) => t.stop()); micStream = null; }
      speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
      useJasperStore.getState().setVoiceState('idle');
    };
  }, [voiceEnabled, lang]);
}

// ─── Register the real engine on the bridge (store → bridge → here) ─────────
registerVoiceBridge({ speak: speakText, stop: stopSpeaking });
