import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useJasperStore } from '../stores/useJasperStore.js';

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
 */
export async function speakText(text, lang = 'ar') {
  if (!text || text.length < 2) return;
  const { apiUrl, apiKey } = useJasperStore.getState();

  // Try server TTS first (natural Egyptian voice)
  if (apiUrl) {
    try {
      const res = await fetch(`${apiUrl}/api/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ text: text.slice(0, 500), lang }),
      });
      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.play().catch(() => {});
        audio.onended = () => URL.revokeObjectURL(url);
        return;
      }
    } catch { /* fall through to browser */ }
  }

  // Fallback: browser speechSynthesis
  if (typeof window === 'undefined' || !window.speechSynthesis) return;
  try {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    u.lang = lang === 'en' ? 'en-GB' : 'ar-EG';
    const match = voices.find((v) => v.lang.includes(lang === 'en' ? 'en-GB' : 'ar'));
    if (match) u.voice = match;
    window.speechSynthesis.speak(u);
  } catch {}
}

// ─── AutoMood Detection ─────────────────────────────────────────────────────────
const moodKeywords = {
  'يلا نشتغل': 'serious', 'شغل': 'serious', 'work': 'serious',
  'تهريج': 'sarcastic', 'هزار': 'sarcastic', 'joke': 'sarcastic',
  'تعبان': 'friend', 'مبسوط': 'friend', 'tired': 'friend',
  'فكر': 'philosopher', 'فلسفة': 'philosopher', 'think': 'philosopher',
};

function detectMood(text) {
  for (const [keyword, mood] of Object.entries(moodKeywords)) {
    if (text.includes(keyword)) return mood;
  }
  return null; // autoMood من الـLLM
}

// ─── Overlay Detection ──────────────────────────────────────────────────────────
const overlayKeywords = {
  'ورشة': 'workshop', 'هولوغرام': 'workshop', 'workshop': 'workshop',
  'ذاكرة': 'memory', 'memory': 'memory',
  'أمان': 'security', 'security': 'security',
  'تدريب': 'training', 'training': 'training',
  'سرب': 'swarm', 'swarm': 'swarm',
  'هندسة': 'engineering', 'engineering': 'engineering',
  'ليلي': 'night-shift', 'night': 'night-shift',
  'صوت': 'voice', 'voice': 'voice',
  'مهارات': 'skills', 'skills': 'skills',
  'تحليلات': 'analytics', 'analytics': 'analytics',
  'سجلات': 'logs', 'logs': 'logs',
  'آيفون': 'iphone', 'iphone': 'iphone',
  'إعدادات': 'settings', 'settings': 'settings',
  'حول': 'about', 'about': 'about',
};

function detectOverlay(text) {
  for (const [keyword, overlay] of Object.entries(overlayKeywords)) {
    if (text.includes(keyword)) return overlay;
  }
  return null;
}

// ─── Wake Response ──────────────────────────────────────────────────────────────
async function wakeResponse(lang) {
  playHudTone('wake');
  await speakText(lang === 'ar' ? 'نعم يا أستاذ يوسف؟' : 'Yes, sir?', lang);
}

// ─── Voice Loop Hook ────────────────────────────────────────────────────────────
export function useVoiceLoop() {
  const navigate = useNavigate();
  const { voiceEnabled, lang, setAwake, setRoutineModal, sendChat, addToast, setVoiceEnabled, setActiveOverlay, setMood } = useJasperStore();
  const recRef = useRef(null);
  const wasAwakeRef = useRef(false);

  useEffect(() => {
    if (!voiceEnabled) { try { recRef.current?.stop(); } catch {} return; }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { addToast('warning', 'Web Speech API unavailable'); setVoiceEnabled(false); return; }
    const rec = new SR();
    rec.continuous = true; rec.interimResults = false; rec.lang = lang === 'ar' ? 'ar-EG' : 'en-US';
    rec.onresult = async (ev) => {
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
          return;
        }
        // Already awake — just acknowledge
        playHudTone('wake');
        return;
      }

      // ─── 2. Overlay detection (open pages by voice) ─────────────────────
      const overlay = detectOverlay(txt);
      if (overlay) {
        setActiveOverlay(overlay);
        addToast('info', `فتح ${overlay}`);
        playHudTone('ping');
        return;
      }

      // ─── 3. AutoMood detection ──────────────────────────────────────────
      const mood = detectMood(txt);
      if (mood) {
        setMood(mood);
        playHudTone('ping');
        return;
      }

      // ─── 4. Routine commands ────────────────────────────────────────────
      if (l.includes('صباح الخير') || l.includes('good morning')) {
        playHudTone('wake'); setAwake(true); setRoutineModal('morning');
        speakText(lang === 'ar' ? 'صباح النور يا يوسف، كل الأنظمة جاهزة.' : 'Good morning, sir.', lang);
      }
      else if (l.includes('نام') || l.includes('sleep')) {
        setRoutineModal('evening'); setAwake(false);
        speakText(lang === 'ar' ? 'تصبح على خير.' : 'Good night, sir.', lang);
      }
      else if (l.includes('ارجع') || l.includes('home')) {
        playHudTone('ping'); navigate('/');
      }
      // ─── 5. Fallback: LLM chat ──────────────────────────────────────────
      else {
        const rep = await sendChat(txt);
        speakText(rep.slice(0, 160), lang);
      }
    };
    try { rec.start(); recRef.current = rec; } catch {}
    return () => { try { rec.stop(); } catch {} };
  }, [voiceEnabled, lang]);
}
