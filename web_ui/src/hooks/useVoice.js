import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useJasperStore, HOLOGRAMS } from '../stores/useJasperStore.js';
import { detectMood } from '../lib/moodEngine.js';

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
  const { apiUrl, apiKey } = store;

  const finish = () => { useJasperStore.getState().setVoiceState('idle'); };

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
        audio.onended = () => { URL.revokeObjectURL(url); finish(); };
        return;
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

// ─── Wake Response ──────────────────────────────────────────────────────────────
async function wakeResponse(lang) {
  playHudTone('wake');
  await speakText(lang === 'ar' ? 'نعم يا أستاذ يوسف؟' : 'Yes, sir?', lang);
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

    // Mic is live → the waveform shows "listening"
    useJasperStore.getState().setVoiceState('listening');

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
        } else {
          playHudTone('wake');
        }
        return;
      }

      // ─── 2. Close hologram (voice) ──────────────────────────────────────
      if (detectHologramClose(txt)) {
        const { activeOverlay } = useJasperStore.getState();
        if (activeOverlay) {
          closeHologram();
          playHudTone('ping');
          speakText(lang === 'ar' ? 'تم الإغلاق.' : 'Closed.', lang);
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
        speakText(lang === 'ar' ? `فتح ${HOLOGRAMS[holo].label.ar}.` : `Opened ${HOLOGRAMS[holo].label.en}.`, lang);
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
        speakText(lang === 'ar' ? 'صباح النور يا يوسف، كل الأنظمة جاهزة.' : 'Good morning, sir.', lang);
      }
      else if (l.includes('نام') || l.includes('sleep')) {
        setRoutineModal('evening'); setAwake(false);
        speakText(lang === 'ar' ? 'تصبح على خير.' : 'Good night, sir.', lang);
      }
      // ─── 6. Fallback: LLM chat (also runs Auto-Mood inside sendChat) ────
      else {
        const rep = await sendChat(txt);
        speakText(rep.slice(0, 160), lang);
      }
    };

    try { rec.start(); recRef.current = rec; } catch {}
    return () => { try { rec.stop(); } catch {} useJasperStore.getState().setVoiceState('idle'); };
  }, [voiceEnabled, lang]);
}
