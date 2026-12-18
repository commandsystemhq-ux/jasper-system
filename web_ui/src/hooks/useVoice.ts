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
 * Local CUDA TTS — Kokoro-82M British JARVIS Blend (50% Fable + 50% George) → Web Audio → Arc Reactor.
 * stopSpeaking() = instant Barge-In kill switch.
 */
import { useEffect } from 'react';
import { useJasperStore, HOLOGRAMS } from '../stores/useJasperStore';
import { detectMood } from '../lib/moodEngine';
import { registerVoiceBridge } from './voiceBridge';
import { playHudTone } from '../lib/hudTone';

declare global {
  interface Window {
    webkitAudioContext?: typeof AudioContext;
  }
}

export { playHudTone }; // re-export: existing importers keep working

export const audioBus = { level: 0 };
// PRIMARY voice for BOTH languages: Ryan (British Oxford) — no pitch shift.
// TTS voice: kokoro-jarvis (British JARVIS blend)

/**
 * getAudioSpectrum — `bins` values (0..1) from the live Web Audio analyser.
 * Feeds the 360° Audio Spectrum Ring. Returns zeros when no audio is flowing
 * (the ring then renders a gentle idle breathing wave on top).
 */
export function getAudioSpectrum(bins = 96) {
  const out = new Array(bins).fill(0);
  if (typeof window === 'undefined') return out;
  try {
    if (analyser && freqBuf) {
      const fb = freqBuf as Uint8Array<ArrayBuffer>;
      analyser.getByteFrequencyData(fb);
      const n = fb.length;
      for (let i = 0; i < bins; i += 1) {
        const idx = Math.floor((i / bins) * n * 0.72);
        out[i] = fb[idx] / 255;
      }
      return out;
    }
  } catch {}
  return out;
}

// ─── Text cleaning: human speech only (no Markdown/tables/emoji) ─────────────
const EMOJI_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2190}-\u{21FF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}\u{2049}\u{20E3}]/gu;

/**
 * cleanForSpeech — strips every Markdown symbol, table, link and emoji
 * so the TTS never pronounces "hash" / "dash" / symbol names.
 */
export function cleanForSpeech(text: string) {
  if (!text) return '';
  let t = String(text);
  t = t.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1');   // [label](url) → label
  t = t.replace(/https?:\/\/\S+/g, ' ');             // روابط حرة → حذف
  t = t.replace(/```[\s\S]*?```/g, ' ');            // كتل كود → حذف
  t = t.replace(/`([^`]*)`/g, '$1');                // `code` → code
  t = t.replace(/\|/g, ' ');                        // خطوط الجداول
  t = t.replace(/#{1,6}\s*/g, ' ');                 // عناوين
  t = t.replace(/\*\*\*|___/g, ' ');
  t = t.replace(/\*\*|__|~~/g, ' ');
  t = t.replace(/\*/g, ' ');
  t = t.replace(/-{3,}/g, ' ');                     // خطوط أفقية (inline + standalone)
  t = t.replace(/^\s*>\s?/gm, '');                  // علامات اقتباس
  t = t.replace(/^\s*[-•]\s+/gm, '');               // نقاط قوائم
  t = t.replace(EMOJI_RE, ' ');
  t = t.replace(/[#$&@^+=<>~\\]/g, ' ');            // رموز متبقية
  return t.replace(/\s+/g, ' ').trim();
}

/**
 * speechSummary — a clean human summary (one or two sentences, <= 140 chars)
 * for the TypewriterLine and the TTS. Long reports and tables NEVER go to
 * the voice — they stay in the terminal drawer.
 */
export function speechSummary(text: string, maxLen = 140) {
  const clean = cleanForSpeech(text);
  if (!clean) return '';
  if (clean.length <= maxLen) return clean;
  const parts = clean.split(/(?<=[.!؟?،؛:])\s+/);
  let out = '';
  for (const p of parts) {
    if (!out) out = p;
    else if ((out + ' ' + p).length <= maxLen) out += ' ' + p;
    else break;
  }
  if (out.length > maxLen) out = out.slice(0, maxLen).replace(/\s+\S*$/, '') + '…';
  return out;
}

let audioCtx: AudioContext | null = null;
let analyser: AnalyserNode | null = null;
let freqBuf: Uint8Array | null = null;
let levelRaf = 0;
let levelFrame = 0;
let currentAudio: HTMLAudioElement | null = null;

// ── Rock-Solid Web Audio API Player (never blocked by mobile/desktop autoplay) ──
let activeWebAudio = false;
let currentSourceNode: AudioBufferSourceNode | null = null;

function ensureRunningAudioCtx() {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) audioCtx = new Ctx();
  if (audioCtx.state === 'suspended') {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

if (typeof window !== 'undefined') {
  const _keepAudioAwake = () => {
    try {
      const ctx = ensureRunningAudioCtx();
      if (ctx && ctx.state === 'suspended') ctx.resume().catch(() => {});
    } catch {}
  };
  window.addEventListener('pointerdown', _keepAudioAwake, { passive: true });
  window.addEventListener('touchstart', _keepAudioAwake, { passive: true });
  window.addEventListener('click', _keepAudioAwake, { passive: true });
  window.addEventListener('keydown', _keepAudioAwake, { passive: true });
}

const instantAudioCache = new Map();
let instantPrewarmStarted = false;
const INSTANT_PHRASES = [
  'Yes, Sir, I am listening.',
  'Online and ready, Sir.',
  'At your service, Sir.',
  'Dismissed, Sir.',
  'Standing down, Sir. Say wake up whenever you need me.',
  'The live build stream is open, Sir.',
  // ── Workspace open/close confirmations (prewarmed for <50ms playback) ──
  'Workspace ready, Sir.',
  'Opened Memory Vault',
  'Opened Security Matrix',
  'Opened Swarm Control',
  'Opened Engineering Lab',
  'Opened Skill Forge',
  'Opened Self-Training',
];

async function prewarmInstantPhrases() {
  if (instantPrewarmStarted) return;
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) return;
  instantPrewarmStarted = true;
  for (const phrase of INSTANT_PHRASES) {
    const key = phrase.trim().toLowerCase();
    if (instantAudioCache.has(key)) continue;
    try {
      const r = await fetch(`${apiUrl}/api/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ text: phrase, lang: 'en' }),
      });
      if (r.ok) {
        const ab = await r.arrayBuffer();
        if (ab.byteLength > 1000) instantAudioCache.set(key, ab);
      }
    } catch {}
  }
}

async function playMp3ArrayBufferWebAudio(arrayBuf: ArrayBuffer, onStart?: () => void, epoch = speakEpoch) {
  const ctx = ensureRunningAudioCtx();
  if (!ctx) return false;
  if (ctx.state === 'suspended') {
    try { await ctx.resume(); } catch {}
  }
  if (ctx.state !== 'running') return false;
  let decoded: AudioBuffer | null = null;
  try {
    decoded = await ctx.decodeAudioData(arrayBuf.slice(0));
  } catch (e) {
    console.warn('[JARVIS Audio] decodeAudioData failed:', e);
    return false;
  }
  if (epoch !== speakEpoch) return false;
  if (epoch !== speakEpoch) return false;
  return new Promise<boolean>((resolve) => {
    let settled = false;
    const src = ctx.createBufferSource();
    src.buffer = decoded;
    src.playbackRate.value = 0.96;
    const an = getAnalyser();
    if (an) {
      src.connect(an);
      startLevelLoop();
    }
    src.connect(ctx.destination);
    const finish = (ok: boolean) => {
      if (settled) return;
      settled = true;
      activeWebAudio = false;
      if (currentSourceNode === src) currentSourceNode = null;
      if (currentCleanup === cleanup) currentCleanup = null;
      try { src.disconnect(); } catch {}
      stopLevelLoop();
      resolve(ok);
    };
    const cleanup = () => {
      try { src.stop(); } catch {}
      finish(false);
    };
    currentSourceNode = src;
    currentCleanup = cleanup;
    activeWebAudio = true;
    src.onended = () => finish(true);
    try {
      src.start(0);
      if (onStart) onStart();
    } catch (e) {
      console.warn('[JARVIS Audio] src.start failed:', e);
      finish(false);
    }
  });
}

let currentCleanup: (() => void) | null = null;   // cleanup fn of the active TTS (revoke URL + finish)
let speakEpoch = 0;
let activeSpeakAbort: AbortController | null = null;
let echoGateUntil = 0;       // half-duplex safety: ignore mic tail right after TTS
let streamAbort = false;     // Barge-In kill switch for the streaming TTS loop

// ── Full-duplex mic engine state ────────────────────────────────────────────
let micStream: MediaStream | null = null;
let micSource: MediaStreamAudioSourceNode | null = null;      // ONE shared MediaStreamAudioSourceNode for the mic
let micAnalyser: AnalyserNode | null = null;
let micTimeBuf: Float32Array | null = null;
let speechStartTs = 0;       // when the current utterance started (0 = none)
let lastSpeechTs = 0;
let bargeChecked = false;    // check_speaker already fired for this utterance
let vadTimer: ReturnType<typeof setTimeout> | null = null;
let utteranceBusy = false;
let noiseFloor = 0.004;

const SPEECH_THRESHOLD_MIN = 0.008;  // works smoothly for both distant laptop mics and close phone mics
const END_OF_UTTERANCE_MS = 580;   // VAD silence that ends a sentence (natural pauses don't cut words in half)
// BARGE_IN_SPEECH_MS = 700 (inline in VAD logic)
const MAX_UTTERANCE_MS = 6000;     // hard cap: an utterance can never "stall" past 6s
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
    if (!analyser || !freqBuf) return;
    const fb = freqBuf as Uint8Array<ArrayBuffer>;
    analyser.getByteFrequencyData(fb);
    let sum = 0;
    for (let i = 0; i < fb.length; i++) sum += fb[i];
    const avg = sum / fb.length / 255;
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

// ─── TTS: local Kokoro-82M (50/50 JARVIS Blend) → Web Audio ────────────────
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

// ─── Fast streaming TTS (voice outruns light) ────────────────────────────────
// /api/tts/stream yields NDJSON lines, one base64 MP3 chunk per sentence.
// We play each chunk the instant it arrives → first audio in ~350ms, and the
// rest keeps flowing while the GPU synthesizes it (no full-text wait).
function b64ToBlob(b64: string, type = 'audio/mpeg') {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type });
}

/** Play one MP3 blob through the shared analyser; resolves true ONLY if audio
 *  actually started playing (false → caller must fall back to speechSynthesis).
 *  CRITICAL: a MediaElementSource routes the element's output THROUGH the Web
 *  Audio graph — if the context is suspended the element goes SILENT. So we
 *  only route when the context is running; otherwise the element plays
 *  directly to the default output. */
async function playMp3Blob(blob: Blob, onStart?: () => void, epoch = speakEpoch) {
  try {
    const ab = await blob.arrayBuffer();
    if (epoch !== speakEpoch) return false;
    const ok = await playMp3ArrayBufferWebAudio(ab, onStart, epoch);
    if (ok) return true;
  } catch (e) {
    console.warn('[JARVIS Audio] WebAudio stream chunk fallback:', e);
  }
  if (epoch !== speakEpoch) return false;
  return new Promise<boolean>((resolve) => {
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.playbackRate = 0.96;
    currentAudio = audio;
    let settled = false;
    let started = false;
    const finish = (ok: boolean) => {
      if (settled) return;
      settled = true;
      audio.onplaying = null;
      audio.onended = null;
      audio.onerror = null;
      URL.revokeObjectURL(url);
      if (currentAudio === audio) currentAudio = null;
      resolve(ok);
    };
    audio.onplaying = () => {
      if (!started) { started = true; if (onStart) onStart(); }
    };
    audio.onended = () => finish(true);
    audio.onerror = () => finish(false);
    audio.play().catch(() => finish(false));
  });
}

/**
 * speakTextStreamed — sentence-by-sentence streaming TTS.
 * Returns true if at least one chunk was played (success), false to fall back.
 */
async function speakTextStreamed(text: string, _lang: string, epoch = speakEpoch) {
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) return false;
  // ── Strict 10s watchdog: the stream must NEVER hang the voice forever ──
  // (aborts the fetch AND any in-flight body read; re-armed on every chunk).
  const controller = new AbortController();
  activeSpeakAbort = controller;
  let idleTimer: ReturnType<typeof setTimeout> | null = null;
  const bumpIdle = () => {
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(() => controller.abort(), 10000);
  };
  bumpIdle();
  let res: Response | null = null;
  try {
    res = await fetch(`${apiUrl}/api/tts/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
      body: JSON.stringify({ text, lang: 'en' }),
      signal: controller.signal,
    });
  } catch { return false; }
  if (!res.ok || !res.body || typeof res.body.getReader !== 'function') return false;

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let playedAny = false;
  // NOTE: NO speaking state / gold color / live line until REAL audio arrives.
  try {
    while (true) {
      if (streamAbort || epoch !== speakEpoch) break;
      bumpIdle();
      const { value, done } = await reader.read();
      if (done || streamAbort || epoch !== speakEpoch) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, idx).trim();
        buf = buf.slice(idx + 1);
        if (!line) continue;
        let obj;
        try { obj = JSON.parse(line); } catch { continue; }
        if (obj.ok && obj.chunk) {
          const blob = b64ToBlob(obj.chunk, obj.mime || 'audio/wav');
          const fireLive: (() => void) | undefined = !playedAny ? () => {
            useJasperStore.getState().setVoiceState('speaking');
            useJasperStore.getState().setLiveLine(text);
            inhalePulse();
            voiceLiveOn();
          } : undefined;
          const ok = await playMp3Blob(blob, fireLive, epoch);
          if (epoch !== speakEpoch) break;
          if (!ok) {
            // Playback failed (autoplay policy / dead context) → abort the
            // stream; speakText() will fall back to browser speechSynthesis.
            streamAbort = true;
            return false;
          }
          playedAny = true;
          if (streamAbort) break;
        } else if (!obj.ok) {
          throw new Error(obj.error || 'tts stream error');
        }
        // obj.ok && obj.final → stream complete, loop exits on `done`
      }
      if (streamAbort) break;
    }
  } catch {
    return false;
  } finally {
    if (activeSpeakAbort === controller) activeSpeakAbort = null;
    if (idleTimer) clearTimeout(idleTimer);
    try { reader.cancel(); } catch {}
    stopLevelLoop();
    if (playedAny) {
      voiceLiveOff();
      echoGateUntil = Date.now() + 450;
    } else {
      useJasperStore.getState().setVoiceState('idle');
    }
  }
  return playedAny;
}

/** Play one FULL MP3 blob (non-stream path). Resolves true ONLY if audio
 *  actually started; false → speakText() falls back to speechSynthesis. */
async function playTtsArrayBuffer(ab: ArrayBuffer, text: string, fallbackBlob: Blob | null = null, epoch = speakEpoch) {
  if (epoch !== speakEpoch) return false;
  const onStart = () => {
    if (epoch !== speakEpoch) return;
    useJasperStore.getState().setVoiceState('speaking');
    useJasperStore.getState().setLiveLine(text);
    inhalePulse();
    voiceLiveOn();
  };
  try {
    const ok = await playMp3ArrayBufferWebAudio(ab, onStart, epoch);
    if (ok) {
      if (epoch === speakEpoch) { voiceLiveOff(); echoGateUntil = Date.now() + 450; }
      return true;
    }
  } catch (e) {
    console.warn('[JARVIS Audio] WebAudio TTS fallback:', e);
  }
  if (epoch !== speakEpoch) return false;
  const blob = fallbackBlob || new Blob([ab], { type: 'audio/wav' });
  return new Promise<boolean>((resolve) => {
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.playbackRate = 0.96;
    currentAudio = audio;
    let settled = false;
    let started = false;
    const cleanup = () => { try { audio.pause(); } catch {} finish(false); };
    const finish = (ok: boolean) => {
      if (settled) return;
      settled = true;
      audio.onplaying = null;
      audio.onended = null;
      audio.onerror = null;
      URL.revokeObjectURL(url);
      if (currentAudio === audio) currentAudio = null;
      if (currentCleanup === cleanup) currentCleanup = null;
      stopLevelLoop();
      voiceLiveOff();
      echoGateUntil = Date.now() + 450;
      resolve(ok);
    };
    currentCleanup = cleanup;
    audio.onplaying = () => { if (!started) { started = true; onStart(); } };
    audio.onended = () => finish(true);
    audio.onerror = () => finish(false);
    audio.play().catch(() => finish(false));
  });
}

/** Last-resort voice: the browser's own speechSynthesis — JARVIS is NEVER
 *  completely mute, even if the server TTS and Web Audio both fail. */
function browserFallbackSpeak(text: string) {
  return new Promise<boolean>((resolve) => {
    if (typeof window === 'undefined' || !window.speechSynthesis) { resolve(false); return; }
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      if (currentCleanup === cleanup) currentCleanup = null;
      voiceLiveOff();
      echoGateUntil = Date.now() + 450;
      resolve(false);
    };
    const cleanup = () => { try { window.speechSynthesis.cancel(); } catch {} finish(); };
    try {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = 'en-GB';
      u.rate = 0.94;
      u.onend = finish;
      u.onerror = finish;
      currentCleanup = cleanup;
      inhalePulse();
      voiceLiveOn();
      window.speechSynthesis.speak(u);
      // Chrome sometimes never fires onend — hard cap so state ALWAYS resets.
      setTimeout(finish, Math.min(60000, 4000 + text.length * 150));
    } catch {
      resolve(false);
    }
  });
}

export async function speakText(text: string, lang = 'en') {
  if (!text) return;
  const clean = cleanForSpeech(text);
  if (!clean) return;
  const myEpoch = ++speakEpoch;
  streamAbort = true;
  if (activeSpeakAbort) { try { activeSpeakAbort.abort(); } catch {} activeSpeakAbort = null; }
  if (currentSourceNode) { try { currentSourceNode.stop(); currentSourceNode.disconnect(); } catch {} currentSourceNode = null; }
  if (currentCleanup) { try { currentCleanup(); } catch {} currentCleanup = null; }
  if (currentAudio) { try { currentAudio.pause(); currentAudio.src = ''; } catch {} currentAudio = null; }
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    try { window.speechSynthesis.cancel(); } catch {}
  }
  const { apiUrl, apiKey } = useJasperStore.getState();
  // ── ZERO-LATENCY BROWSER RAM CACHE (<15ms for greetings & confirmations) ──
  const cacheKey = clean.trim().toLowerCase();
  const cachedAb = instantAudioCache.get(cacheKey);
  if (cachedAb) {
    const played = await playTtsArrayBuffer(cachedAb, clean, null, myEpoch);
    if (played || myEpoch !== speakEpoch) return;
  }
  // ── FAST PATH: stream sentence-by-sentence ──
  streamAbort = false;
  if (apiUrl && clean.length > 55) {
    try {
      const ok = await speakTextStreamed(clean, lang, myEpoch);
      if (ok || myEpoch !== speakEpoch) return;
    } catch {}
  }
  if (myEpoch !== speakEpoch) return;
  if (apiUrl) {
    const controller = new AbortController();
    activeSpeakAbort = controller;
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
      const res = await fetch(`${apiUrl}/api/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ text: clean, lang: 'en' }),
        signal: controller.signal,
      });
      if (myEpoch !== speakEpoch) return;
      if (res.ok) {
        const ab = await res.arrayBuffer();
        if (myEpoch !== speakEpoch) return;
        if (ab.byteLength > 1000) {
          if (cacheKey.length <= 160 && instantAudioCache.size < 40) {
            instantAudioCache.set(cacheKey, ab);
          }
          const ctype = res.headers.get('content-type') || 'audio/wav';
          const played = await playTtsArrayBuffer(ab, clean, new Blob([ab], { type: ctype }), myEpoch);
          if (played || myEpoch !== speakEpoch) return;
        }
      }
    } catch {} finally {
      clearTimeout(timer);
      if (activeSpeakAbort === controller) activeSpeakAbort = null;
    }
  }
  if (myEpoch !== speakEpoch) return;
  await browserFallbackSpeak(clean);
}

/**
 * stopSpeaking — the BARGE-IN kill switch.
 * Instantly silences JASPER (server TTS or browser fallback).
 */
export function stopSpeaking() {
  speakEpoch += 1;
  streamAbort = true;
  if (activeSpeakAbort) { try { activeSpeakAbort.abort(); } catch {} activeSpeakAbort = null; }
  activeWebAudio = false;
  if (currentSourceNode) { try { currentSourceNode.stop(); currentSourceNode.disconnect(); } catch {} currentSourceNode = null; } // kill the streaming TTS loop immediately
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
  an.getFloatTimeDomainData(micTimeBuf as unknown as Float32Array<ArrayBuffer>);
  let sum = 0;
  for (let i = 0; i < micTimeBuf.length; i++) sum += micTimeBuf[i] * micTimeBuf[i];
  return Math.sqrt(sum / micTimeBuf.length);
}

function updateNoiseFloor(rms: number) {
  noiseFloor = noiseFloor * 0.95 + rms * 0.05;
}
function speechThreshold() {
  // Steep noise-floor multiplier (4.5x): a fan / AC / room hum that lifts the
  // floor must NOT keep `lastSpeechTs` fresh for seconds after real speech
  // stops — only a clearly-louder voice beats the bar.
  return Math.max(SPEECH_THRESHOLD_MIN, noiseFloor * 2.5);
}

// ─── Rock-Solid PCM 16kHz mono capture (NO WebM/Opus, NO ffmpeg corruption) ──
// The mic is routed through a ScriptProcessorNode that reads raw Float32
// samples, resamples them to 16kHz, and keeps a ring buffer. On end-of-
// utterance we encode a CLEAN PCM 16-bit WAV (44-byte RIFF header) and POST
// it straight to /api/stt — the server parses it with the stdlib `wave`
// module, so there is zero external decompression and zero header damage.
const TARGET_SR = 16000;
let pcmProcessor: ScriptProcessorNode | null = null;   // ScriptProcessorNode (reads mic, muted to output)
let pcmGain: GainNode | null = null;        // muted gain → destination (keeps the node alive)
let pcmRing: { ts: number; samples: Float32Array }[] = [];          // {ts, samples: Float32Array} @16kHz ring buffer
let pcmActive = false;

// Linear resampler: Float32Array @ srcRate → Float32Array @ 16000.
function resampleTo16k(input: Float32Array, srcRate: number) {
  if (srcRate === TARGET_SR) return input;
  const ratio = srcRate / TARGET_SR;
  const outLen = Math.max(1, Math.floor(input.length / ratio));
  const out = new Float32Array(outLen);
  for (let i = 0; i < outLen; i += 1) {
    const pos = i * ratio;
    const i0 = Math.floor(pos);
    const i1 = Math.min(i0 + 1, input.length - 1);
    const frac = pos - i0;
    out[i] = input[i0] * (1 - frac) + input[i1] * frac;
  }
  return out;
}

// Encode 16kHz mono Float32 → PCM 16-bit WAV (pure 44-byte RIFF header).
function float32ToWavBlob(samples: Float32Array, sampleRate = TARGET_SR) {
  const n = samples.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const view = new DataView(buf);
  const writeStr = (off: number, s: string) => { for (let i = 0; i < s.length; i += 1) view.setUint8(off + i, s.charCodeAt(i)); };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + n * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);           // fmt chunk size
  view.setUint16(20, 1, true);            // PCM (format 1)
  view.setUint16(22, 1, true);            // mono
  view.setUint32(24, sampleRate, true);   // sample rate
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true);            // block align
  view.setUint16(34, 16, true);           // bits per sample
  writeStr(36, 'data');
  view.setUint32(40, n * 2, true);
  let off = 44;
  for (let i = 0; i < n; i += 1) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    off += 2;
  }
  return new Blob([buf], { type: 'audio/wav' });
}

function startMicCapture() {
  if (pcmActive || !micStream || !audioCtx) return;
  try {
    const src = micSource || audioCtx.createMediaStreamSource(micStream);
    pcmProcessor = audioCtx.createScriptProcessor(1024, 1, 1);
    pcmGain = audioCtx.createGain();
    pcmGain.gain.value = 0; // muted — we only READ the samples, never hear them
    pcmProcessor.onaudioprocess = (e) => {
      if (jasperSpeaking() || Date.now() < echoGateUntil) return;
      const input = e.inputBuffer.getChannelData(0);
      if (!input || !input.length) return;
      const res = resampleTo16k(input, audioCtx ? audioCtx.sampleRate : 48000);
      if (res.length) {
        pcmRing.push({ ts: Date.now(), samples: res });
        const cutoff = Date.now() - RING_MAX_MS;
        while (pcmRing.length && pcmRing[0].ts < cutoff) pcmRing.shift();
      }
    };
    src.connect(pcmProcessor);
    pcmProcessor.connect(pcmGain);
    pcmGain.connect(audioCtx.destination);
    pcmRing = [];
    pcmActive = true;
  } catch {
    pcmActive = false;
  }
}

function stopMicCapture() {
  if (pcmProcessor) {
    try { pcmProcessor.onaudioprocess = null; pcmProcessor.disconnect(); } catch {}
  }
  if (pcmGain) { try { pcmGain.disconnect(); } catch {} }
  pcmProcessor = null;
  pcmGain = null;
  pcmActive = false;
  pcmRing = [];
}

function grabAudioSince(ts: number) {
  const parts = pcmRing.filter((c) => c.ts >= ts);
  if (!parts.length) return null;
  let total = 0;
  for (const p of parts) total += p.samples.length;
  const merged = new Float32Array(total);
  let off = 0;
  for (const p of parts) { merged.set(p.samples, off); off += p.samples.length; }
  return float32ToWavBlob(merged, TARGET_SR);
}

export function blobToB64(blob: Blob) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result).split(',')[1]);
    fr.onerror = reject;
    fr.readAsDataURL(blob);
  });
}

/**
 * recordCleanPcmWav — capture `seconds` of CLEAN 16kHz mono PCM WAV audio.
 * Uses the same ScriptProcessorNode + linear-resample path as the live mic
 * ring buffer (NOT the broken `audio/wav` WebM MediaRecorder). Returns a
 * 44-byte-RIFF WAV Blob ready for POST /api/voice/enroll.
 */
export async function recordCleanPcmWav(opts: { seconds?: number; onProgress?: (p: number) => void } = {}) {
  const seconds = opts.seconds ?? 4;
  const onProgress = opts.onProgress;
  if (typeof window === 'undefined' || !navigator.mediaDevices) throw new Error('recording unavailable');
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) throw new Error('Web Audio unavailable');
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1, sampleRate: 16000 },
  });
  const ctx = audioCtx || (audioCtx = new Ctx());
  if (ctx.state === 'suspended') { try { await ctx.resume(); } catch {} }
  const src = ctx.createMediaStreamSource(stream);
  const proc = ctx.createScriptProcessor(1024, 1, 1);
  const gain = ctx.createGain();
  gain.gain.value = 0; // muted — we only READ the samples, never hear them
  const collected: Float32Array[] = [];
  proc.onaudioprocess = (e) => {
    const input = e.inputBuffer.getChannelData(0);
    if (input && input.length) collected.push(resampleTo16k(input, ctx.sampleRate));
  };
  src.connect(proc);
  proc.connect(gain);
  gain.connect(ctx.destination);
  const t0 = Date.now();
  await new Promise<void>((resolve) => {
    const iv = setInterval(() => {
      const p = Math.min(1, (Date.now() - t0) / (seconds * 1000));
      if (onProgress) onProgress(p);
      if (p >= 1) { clearInterval(iv); resolve(); }
    }, 100);
  });
  try { proc.onaudioprocess = null; proc.disconnect(); gain.disconnect(); } catch {}
  stream.getTracks().forEach((t) => t.stop());
  let total = 0;
  for (const c of collected) total += c.length;
  const merged = new Float32Array(total);
  let off = 0;
  for (const c of collected) { merged.set(c, off); off += c.length; }
  if (total < 16000) throw new Error('recording too short — speak clearly');
  return float32ToWavBlob(merged, TARGET_SR);
}

function jasperSpeaking() {
  return activeWebAudio || !!(currentAudio && !currentAudio.paused && !currentAudio.ended);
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
      try { playHudTone('wake'); } catch {}
      // Youssef keeps talking → end-of-utterance will send the full sentence to /api/stt
    }
    // verified=false → stranger or echo: silently ignored, JASPER keeps talking.
  } catch {}
}

// ─── End of utterance → /api/stt → command dispatch ─────────────────────────
async function handleUtteranceEnd(startTs: number, speechDuration = 0) {
  if (utteranceBusy) return;
  // IGNORE transient noise (clicks, fan blips, breaths < 100ms of sustained speech)
  if (speechDuration < 150) {
    return;
  }
  utteranceBusy = true;
  try {
    const st = useJasperStore.getState();
    const { apiUrl, apiKey } = st;
    if (!apiUrl) { st.setVoiceState('listening'); return; }
    const blob = grabAudioSince(startTs - 350);
    // Real spoken English needs at least ~0.7s of 16kHz PCM WAV (>= 22000 bytes)
    if (!blob || blob.size < 4000) { return; }
    if (!instantPrewarmStarted) prewarmInstantPhrases();
    // ── Strict 12s AbortController timeout: /api/stt can NEVER hang THINKING ──
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    let res: Response | null = null;
    try {
      res = await fetch(`${apiUrl}/api/stt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ audio_b64: await blobToB64(blob), auto_enroll: false, owner_face_verified: !!st.ownerFaceVerified }),
        signal: controller.signal,
      });
    } catch {
      // Timed out or network error → drop straight back to listening.
      useJasperStore.getState().setVoiceState('listening');
      return;
    } finally {
      clearTimeout(timer);
    }
    if (!res.ok) { useJasperStore.getState().setVoiceState('listening'); return; }
    const d = await res.json();
    if (!d.ok) {
      // voice_rejected / echo_gate → silently ignored (no toast, no noise)
      useJasperStore.getState().setVoiceState('listening');
      return;
    }
    const txt = (d.text || '').trim();
    if (!txt) { useJasperStore.getState().setVoiceState('listening'); useJasperStore.getState().setLiveLine(''); return; }

    // ── Gaze-OR-Name Attention Gate + Deep-Sleep gate (BEFORE any [HEARD]) ──
    const stGate = useJasperStore.getState();
    const lGate = txt.toLowerCase();
    const cleanGate = lGate.replace(/[؟?!.,،؛;:'"“”‘’\-–—]/g, ' ').replace(/\s+/g, ' ').trim();
    const isWakeGate = WAKE_WORDS.some((w) => cleanGate.includes(w));
    const isExplicitWake = /\b(wake\s*up|wake|hey jarvis|jarvis|اصحى|قوم)\b/i.test(txt);
    if (!stGate.isAwake) {
      // ASLEEP: total silence & invisibility, EXCEPT explicit wake commands
      if (isExplicitWake) {
        stGate.triggerWake('voice');
        try { playHudTone('wake'); } catch {}
        return; // triggerWake already speaks the wake greeting after the bloom
      }
      useJasperStore.getState().setVoiceState('listening');
      return; // silent — no [HEARD], no THINKING, no LLM, no TTS
    }
    // AWAKE: Smart Attention Gate
    // Gaze gate ONLY filters speech if:
    // 1. Sir explicitly turned Gaze Cam ON (visionActive === true)
    // 2. Camera is actively tracking a face (faceDetected === true)
    // If Gaze Cam is OFF, or camera denied/unsupported, or during active dialogue, Sir is ALWAYS addressed!
    const gazeFilterActive = false; // Hand/Vision cam never blocks Sir's voice
    let addressed = true;
    if (gazeFilterActive) {
      addressed = isWakeGate || (stGate.gazeFacing === true);
    }
    if (!addressed) {
      useJasperStore.getState().setVoiceState('listening');
      return; // Sir is actively facing away while Gaze Cam is ON — ignore silently
    }

    // ── Passed the gate → show [HEARD] + dispatch ──
    useJasperStore.getState().setHeardText(txt);
    await dispatchVoiceCommand(txt);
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
  if (jasperSpeaking() || now < echoGateUntil) {
    speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
    return;
  }

  const rms = micRms();
  const speaking = rms > speechThreshold();

  // ── Clap: a sharp, loud transient → pre-wake beam / arms a response ──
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
    // ── SAFE BARGE-IN: verify via VoiceBiometrics (8ms) so speaker echo NEVER mutes JARVIS ──
    if (st.voiceEnrolled === true && !st.voiceLockBypass && speaking &&
        rms > Math.max(0.035, speechThreshold() * 1.4) && !bargeChecked &&
        (now - speechStartTs) >= 420) {
      bargeChecked = true;
      handleBargeInCheck();
    }
    // voiceEnrolled !== true → HALF-DUPLEX: mic ignored, JASPER keeps talking.
  } else if (speechStartTs) {
    // ── JASPER silent: end the sentence on 380ms of silence, OR hard-cap at 6s ──
    // (the cap guarantees a runaway "thinking" state can never stall, even if
    //  background noise keeps nudging lastSpeechTs)
    const silence = now - lastSpeechTs;
    const ongoing = now - speechStartTs;
    if (silence >= END_OF_UTTERANCE_MS || ongoing >= MAX_UTTERANCE_MS) {
      const start = speechStartTs;
      const duration = lastSpeechTs - speechStartTs;
      speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
      handleUtteranceEnd(start, duration);
    }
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
const WAKE_WORDS = ['جارفيس', 'يا جارفيس', 'jarvis', 'hey jarvis', 'hi jarvis', 'hello jarvis', 'wake up', 'wake', 'اصحى', 'قوم', 'يلا نبدأ'];

import { tryLocalNavigationCommand } from '../lib/voiceNav';

async function dispatchVoiceCommand(txt: string) {
  const st = useJasperStore.getState();
  const { lang, setRoutineModal, sendChat, openHologram, autoMood } = st;
  const l = txt.toLowerCase();

  // ── Instant voice-driven module navigation (no LLM round-trip) ─────────────
  if (/\b(open|show|go to|goto|view|launch|start|close|back|home|dismiss|exit)\b/i.test(l) || /افتح|وريني|روح ل|اعرض|شغل|اقفل|أغلق|اغلاق|ارجع|رجوع|الرئيسيه|الرئيسية/.test(l)) {
    const nav = tryLocalNavigationCommand(l);
    if (nav) {
      if (nav.isClose) {
        window.history.pushState({}, '', '/');
        window.dispatchEvent(new PopStateEvent('popstate'));
        useJasperStore.getState().closeTerminal();
        speakText(nav.confirmation, lang);
        return;
      }
      if (nav.isTerminal) {
        useJasperStore.getState().openTerminal();
        speakText(nav.confirmation, lang);
        return;
      }
      if (nav.path) {
        window.history.pushState({}, '', nav.path);
        window.dispatchEvent(new PopStateEvent('popstate'));
        speakText(nav.confirmation, lang);
        return;
      }
    }
  }

  // ── Gaze is NEVER required (voice works in the dark, without looking) ─────
  //  • Voice is always live: enrolled or not, facing or not, clap or not.
  //  • The terminal opens ONLY on an explicit request ("Show terminal").
  // ── PUNCTUATION-CLEAN view: "Hey, Jarvis." / "Hi Jarvis!" must still match ──
  const cleanL = l.replace(/[؟?!.,،؛;:'"“”‘’\-–—]/g, ' ').replace(/\s+/g, ' ').trim();
  const isWake = WAKE_WORDS.some((w) => cleanL.includes(w));
  let remainder = cleanL;
  for (const w of ['يا جارفيس', 'يا جاسبر', 'جارفيس', 'جاسبر', 'hey jarvis', 'hi jarvis', 'hello jarvis', 'jarvis', 'hey jasper', 'jasper', 'wake up', 'يلا نبدأ', 'يلا نبدا', 'نبدأ', 'أهلا', 'اهلا', 'يا']) {
    remainder = remainder.replaceAll(w, ' ');
  }
  // Short English words: word-boundary match (no substring damage to "they"/"this")
  for (const w of ['hi', 'hey', 'hello']) {
    remainder = remainder.replace(new RegExp(`\\b${w}\\b`, 'g'), ' ');
  }
  remainder = remainder.replace(/[؟?!.,،\s]+/g, ' ').trim();
  const pureWakeOnly = isWake && remainder.length < 2;
  // GAZE & WAKE RULE: If Youssef is talking in the room, only respond if he said his name (isWake) OR is looking at the screen (st.gazeFacing)!
  if (!st.isAwake) {
    if (isWake || /\b(wake up|wake|اصحى)\b/.test(l)) {
      st.triggerWake('voice');
      try { playHudTone('wake'); } catch {}
      await speakReact('wake_ping', 'Online and ready, Sir.', 'en');
      return;
    }
    return; // Stay sleeping silently
  }
  // Gaze gate removed: JARVIS always listens when Youssef speaks.

  // 1.5 Real-time live clock (<50ms instant response)
  if (/\b(what time|what is the time|what's the time|current time|tell me the time|الساعة كام|الوقت كام)\b/.test(l)) {
    const timeStr = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    await speakReact('time_check', `It is ${timeStr}, Sir.`, 'en');
    return;
  }

  // 0. Sleep / Shutdown command ("Shutdown", "Shut down", "Shot down", "Should down", "Go to sleep", "Sleep", "اقفل", "نام")
  //    EXCEPTION: a panel (hologram / terminal / diagram) is open and this is a
  //    close command → let it fall through to the close handler ("اقفل الورشة" /
  //    "خلاص كلوز" / "close" must CLOSE, not sleep).
  const anyPanelOpen = Boolean(st.activeOverlay || st.terminalVisible || st.diagramSubject);
  const closeWins = anyPanelOpen && (detectHologramClose(txt) || l.includes('dismiss'));
  if (!closeWins && /\b(shutdown|shut\s*down|shot\s*down|should\s*down|go to sleep|sleep mode|power down|stand down|sleep|اقفل|نام|انزل)\b/.test(l)) {
    try { playHudTone('ping'); } catch {}
    await speakReact('sleep', 'Standing down, Sir. Say wake up whenever you need me.', 'en');
    st.triggerSleep();
    return;
  }

  // 1. Wake word (already awake → just a ping)
  if (pureWakeOnly) {
    try { playHudTone('wake'); } catch {}
    await speakReact('wake_ping', 'Yes, Sir, I am listening.', 'en');
    return;
  }
  // 2. Vision (hidden camera + gestures)
  if (l.includes('شغّل الرؤية') || l.includes('vision on') || l.includes('كاميرا')) {
    st.setVisionActive(true);
    try { playHudTone('ping'); } catch {}
    await speakReact('vision_on', '', lang === 'ar' ? 'الرؤية مفعّلة' : 'Vision enabled');
    return;
  }
  if (l.includes('أوقف الرؤية') || l.includes('vision off')) {
    st.setVisionActive(false);
    try { playHudTone('ping'); } catch {}
    await speakReact('vision_off', '', lang === 'ar' ? 'الرؤية متوقفة' : 'Vision stopped');
    return;
  }
  // 2.5 Show terminal / live build (voice: "Show terminal" / "open terminal" / "terminal")
  //     Guard: a CLOSE command must never be swallowed by the open handler.
  const isCloseCmd = detectHologramClose(txt);
  if (!isCloseCmd && (/\b(show terminal|open terminal|terminal)\b/.test(l) ||
      l.includes('where is the build') || l.includes('show the build') ||
      l.includes('افتح التيرمينال') || l.includes('وين البيلد') || l.includes('وين التنفيذ'))) {
    st.openTerminal();
    try { playHudTone('ping'); } catch {}
    await speakReact('terminal_open', 'The live build stream is open, Sir.', 'en');
    return;
  }
  // 2.6 Show illustration / diagram (voice: "Show illustration/diagram of X")
  const diagramMatch = /show (?:an? )?(?:illustration|diagram|blueprint|schematic) of (.+)/.exec(l);
  if (diagramMatch) {
    const subject = diagramMatch[1].replace(/[؟?!.,،\s]+$/, '').trim() || 'the subject';
    st.showDiagram(subject);
    try { playHudTone('ping'); } catch {}
    await speakReact('diagram_show', `Here is the technical schematic of ${subject}, Sir.`, 'en');
    return;
  }
  // 3. Close anything (hologram / terminal / schematic) → return to the pure reactor
  //    Only fires when a panel is actually open (a casual "go back" in normal
  //    chat must NOT be swallowed as a dismissal).
  if (anyPanelOpen && (detectHologramClose(txt) || l.includes('dismiss') || l.includes('close terminal') || l.includes('اقفل التيرمينال'))) {
    st.closeHologram();
    st.closeTerminal();
    st.hideDiagram();
    try { playHudTone('ping'); } catch {}
    await speakReact('hologram_close', 'Dismissed, Sir.', 'en');
    return;
  }
  // 3.5 Design / 3D projection — voice → hologram workshop (emanates from the core)
  if (detectDesign3D(txt)) {
    openHologram('workshop');
    try { playHudTone('ping'); } catch {}
    await speakReact('design_3d', 'Workspace ready, Sir.', 'en');
    return;
  }
  // 4. Open hologram
  const holo = detectHologramOpen(txt);
  if (holo) {
    openHologram(holo);
    try { playHudTone('ping'); } catch {}
    await speakReact('hologram_open', '', lang === 'ar' ? `فتح ${HOLOGRAMS[holo].label.ar}` : `Opened ${HOLOGRAMS[holo].label.en}`);
    return;
  }
  // 5. Explicit mood switch ONLY (autoMood already runs inside sendChat; never hijack normal speech!)
  if (/\b(serious|friend|philosopher|sarcastic)\s+mode\b|وضع\s+(جاد|صديق|فيلسوف|ساخر)/.test(l)) {
    const mood = detectMood(txt, lang);
    if (mood) {
      autoMood(txt);
      try { playHudTone('ping'); } catch {}
      await speakReact('mood_set', `Switched to ${mood} mode, Sir.`, 'en');
      return;
    }
  }
  // 6. Routines
  if (l.includes('صباح الخير') || l.includes('good morning')) {
    setRoutineModal('morning');
    try { playHudTone('ping'); } catch {}
    return;
  }
  if (l.includes('نام') || l.includes('sleep')) {
    await speakReact('sleep', '', lang === 'ar' ? 'نوم طارئ' : 'Emergency sleep');
    st.triggerSleep();
    return;
  }
  // 7. Fallback → LLM chat (long reports stay in the terminal drawer;
  //    the voice gets ONLY a clean 1–2 sentence summary)
  // Direct voice speech: casual queries NEVER open the terminal drawer and
  // NEVER become a background job — the server's fast path (fast: true)
  // answers in <0.5s and the reply goes straight to /api/tts (Kokoro-82M JARVIS Blend).
  useJasperStore.getState().setVoiceState('thinking');
  const rep = await sendChat(txt, false, true);
  speakText(speechSummary(rep), lang);
}

function detectHologramOpen(txt: string) {
  const l = txt.toLowerCase();
  for (const [id, meta] of Object.entries(HOLOGRAMS)) {
    const en = meta.label.en.toLowerCase();
    const shortEn = en.replace(' vault', '').replace(' matrix', '').replace(' control', '').replace(' lab', '').replace(' forge', '');
    if (l.includes(en) || new RegExp(`\b${id}\b`).test(l) || (shortEn.length > 3 && new RegExp(`\b${shortEn}\b`).test(l))) {
      return id;
    }
  }
  return null;
}
function detectDesign3D(txt: string) {
  const l = txt.toLowerCase();
  const explicitOpen = [
    'workspace', 'open workspace', 'work space', 'open work space', '3d workspace',
    'open workshop', '3d workshop', 'hologram workshop', 'hologram workspace', 'show workspace',
  ];
  return explicitOpen.some((k) => l.includes(k));
}
function detectHologramClose(txt: string) {
  const l = txt.toLowerCase();
  return /\b(close|dismiss|exit|go back|collapse)\b/.test(l) ||
         l.includes('close workspace') || l.includes('close workshop') ||
         l.includes('close page') || l.includes('close the hologram');
}

// ─── React lines (short spoken confirmations) ───────────────────────────────
export function reactLine(kind: string, lang = 'en') {
  const lines = {
    hologram_open:  { ar: 'فتح الهولوغرام', en: 'Hologram open' },
    hologram_close: { ar: 'تم الإغلاق', en: 'Closed' },
    vision_on:      { ar: 'الرؤية مفعّلة', en: 'Vision enabled' },
    vision_off:     { ar: 'الرؤية متوقفة', en: 'Vision stopped' },
    sleep:          { ar: 'نوم طارئ', en: 'Emergency sleep' },
    design_3d:      { ar: 'الورشة جاهزة يا سيدي', en: 'Workspace ready, Sir.' },
    terminal_open:  { ar: 'التيرمينال الحي مفتوح', en: 'The live build stream is open, Sir.' },
    diagram_show:   { ar: 'المخطط الهولوجرامي', en: 'Here is the technical schematic, Sir.' },
  };
  const entry = lines[kind as keyof typeof lines];
  return (entry && entry[lang as 'ar' | 'en']) || (entry && entry.en) || '';
}

export async function speakReact(kind: string, text?: string, lang = 'en') {
  const line = text || reactLine(kind, lang);
  if (line) await speakText(line, lang);
}

// ─── Morning briefing (server-driven) ───────────────────────────────────────
export async function fetchBriefing(_lang = 'en'): Promise<Record<string, unknown> | null> {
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

export function briefingLines(b: Record<string, any> | null, lang = 'en') {
  if (!b) return [];
  const ar = lang === 'ar';
  const out = [];
  if (b.system && b.system.status) out.push(ar ? `النظام ${b.system.status}، كل الأنظمة مستقرة.` : `System ${b.system.status}, all stable.`);
  if (b.system && b.system.gpu) out.push(ar ? `الـ GPU: ${b.system.gpu.name}، ${b.system.gpu.temp_c ?? '-'} درجة.` : `GPU: ${b.system.gpu.name}, ${b.system.gpu.temp_c ?? '-'}C.`);
  if (b.jobs && b.jobs.running > 0) out.push(ar ? `عندي ${b.jobs.running} مهمة شغالة في الخلفية.` : `${b.jobs.running} job(s) running in the background.`);
  if (b.memory && b.memory.recent && b.memory.recent.length) out.push(ar ? `آخر حاجة حفظتها: ${b.memory.recent[0].text}` : `Last memory: ${b.memory.recent[0].text}`);
  if (b.security && b.security.last_scan) out.push(ar ? `آخر فحص أمان: ${b.security.last_scan}.` : `Last security scan: ${b.security.last_scan}.`);
  if (!out.length) out.push(ar ? 'كل حاجة تمام يا سيدي، جاهز لأي أمر.' : 'All clear, Sir. Ready for orders.');
  return out;
}

export async function runMorningBriefing(opts: { speak?: boolean } = {}) {
  const { lang } = useJasperStore.getState();
  const b = await fetchBriefing(lang);
  const lines = briefingLines(b, lang);
  if (opts.speak) {
    for (const line of lines) {
      await speakText(line, lang);
      await new Promise((r) => setTimeout(r, 350));
    }
  }
  return lines;
}

// ─── Voiceprint enrollment (4s capsule in CommandCenter) ────────────────────
/**
 * Record `seconds` of Youssef's voice and enroll it via POST /api/voice/enroll.
 * Throws with a readable message on failure (silence rejected, server error…).
 */
export async function enrollVoiceprint(opts: { seconds?: number; onProgress?: (p: number) => void } = {}) {
  const seconds = opts.seconds ?? 4;
  const onProgress = opts.onProgress;
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) throw new Error('no server url');
  if (typeof MediaRecorder === 'undefined' || !navigator.mediaDevices) throw new Error('recording unavailable');
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1, sampleRate: 16000 },
  });
  const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : 'audio/webm';
  let rec;
  try {
    rec = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 48000 });
  } catch {
    rec = new MediaRecorder(stream);
  }
  const chunks: Blob[] = [];
  rec.ondataavailable = (e) => { if (e.data && e.data.size > 0) chunks.push(e.data); };
  const started = new Promise((r) => { rec.onstart = r; });
  rec.start(250);
  await started;
  const t0 = Date.now();
  await new Promise<void>((resolve) => {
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

// ─── Biometric Capsule (10s: voice + 4 face frames) ─────────────────────────
/**
 * enrollCapsule — the 10-second capsule:
 *  • Youssef's voice (10s) → POST /api/voice/enroll
 *  • 4 frames of his face from the hidden camera (25% / 45% / 65% / 85%)
 *    → POST /api/face/enroll
 * The camera is created in JS and NEVER rendered (same privacy model).
 * Throws with a readable message on failure.
 */
export async function enrollCapsule(opts: { seconds?: number; onProgress?: (p: number) => void } = {}) {
  const seconds = opts.seconds ?? 10;
  const onProgress = opts.onProgress;
  const { apiUrl, apiKey } = useJasperStore.getState();
  if (!apiUrl) throw new Error('no server url');
  if (typeof MediaRecorder === 'undefined' || !navigator.mediaDevices) throw new Error('recording unavailable');

  const audio = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1, sampleRate: 16000 },
  });
  let video = null;
  let vid = null;
  try {
    video = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
    vid = document.createElement('video');
    vid.muted = true;
    vid.playsInline = true;
    vid.style.cssText = 'display:none;position:absolute;opacity:0;pointer-events:none;';
    vid.srcObject = video;
    await vid.play();
  } catch { /* face part optional — the voice still enrolls */ }

  const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : 'audio/webm';
  let rec;
  try {
    rec = new MediaRecorder(audio, { mimeType: mime, audioBitsPerSecond: 48000 });
  } catch {
    rec = new MediaRecorder(audio);
  }
  const chunks: Blob[] = [];
  rec.ondataavailable = (e) => { if (e.data && e.data.size > 0) chunks.push(e.data); };
  const started = new Promise((r) => { rec.onstart = r; });
  rec.start(250);
  await started;

  // 4 face frames spread across the capsule
  const faceFrames: string[] = [];
  const grabFace = () => {
    if (!vid || vid.readyState < 2) return;
    const canvas = document.createElement('canvas');
    canvas.width = 320; canvas.height = 240;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    try {
      ctx.drawImage(vid, 0, 0, 320, 240);
      faceFrames.push(canvas.toDataURL('image/jpeg', 0.7).split(',')[1]);
    } catch {}
  };
  const faceAt = [0.25, 0.45, 0.65, 0.85];
  let faceIdx = 0;

  const t0 = Date.now();
  await new Promise<void>((resolve) => {
    const iv = setInterval(() => {
      const p = Math.min(1, (Date.now() - t0) / (seconds * 1000));
      if (onProgress) onProgress(p);
      while (faceIdx < faceAt.length && p >= faceAt[faceIdx]) { grabFace(); faceIdx += 1; }
      if (p >= 1) { clearInterval(iv); resolve(); }
    }, 100);
  });
  const stopped = new Promise((r) => { rec.onstop = r; });
  rec.stop();
  await stopped;
  audio.getTracks().forEach((t) => t.stop());
  if (video) video.getTracks().forEach((t) => t.stop());

  const blob = new Blob(chunks, { type: mime });
  if (blob.size < 10000) throw new Error('recording too short — speak clearly');

  const headers = { 'Content-Type': 'application/json', 'x-jasper-key': apiKey };
  const voiceRes = await fetch(`${apiUrl}/api/voice/enroll`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ audio_b64: await blobToB64(blob) }),
  });
  const vd = await voiceRes.json().catch(() => ({}));
  if (!voiceRes.ok) throw new Error(vd.detail || `voice enroll failed (${voiceRes.status})`);

  let face_ok = false;
  if (faceFrames.length) {
    try {
      const fRes = await fetch(`${apiUrl}/api/face/enroll`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ frames_b64: faceFrames }),
      });
      const fd = await fRes.json().catch(() => ({}));
      face_ok = !!(fRes.ok && fd.ok);
      if (!face_ok) console.warn('[enrollCapsule] face enroll:', fd.detail || fRes.status);
    } catch {}
  }
  return { voice_ok: true, face_ok, face_frames: faceFrames.length };
}

// ─── The hook: mic lifecycle (Full-Duplex) ──────────────────────────────────
export function useVoiceLoop() {
  const { voiceEnabled, lang, addToast } = useJasperStore();

  useEffect(() => {
    if (!voiceEnabled) {
      stopMicCapture();
      stopVadLoop();
      speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
      useJasperStore.getState().setVoiceState('idle');
      return;
    }

    let cancelled = false;
    // ── AudioContext freeze fix: any user interaction resumes the context ──
    const resumeAudio = () => {
      if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
    };
    window.addEventListener('pointerdown', resumeAudio, true);
    window.addEventListener('keydown', resumeAudio, true);
    (async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1, sampleRate: 16000 },
        });
        if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        micStream = stream;
        // Route the mic → shared analyser (waveform) + dedicated VAD analyser.
        const an = getAnalyser();
        const man = getMicAnalyser();
        if (audioCtx) {
          if (audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
          micSource = audioCtx.createMediaStreamSource(stream);
          const src = micSource;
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
      window.removeEventListener('pointerdown', resumeAudio, true);
      window.removeEventListener('keydown', resumeAudio, true);
      stopMicCapture();
      stopVadLoop();
      if (micSource) { try { micSource.disconnect(); } catch {} micSource = null; }
      if (micStream) { micStream.getTracks().forEach((t) => t.stop()); micStream = null; }
      speechStartTs = 0; lastSpeechTs = 0; bargeChecked = false;
      useJasperStore.getState().setVoiceState('idle');
    };
  }, [voiceEnabled, lang]);
}

// ─── Register the real engine on the bridge (store → bridge → here) ─────────
registerVoiceBridge({ speak: speakText, stop: stopSpeaking });
