import { useState } from 'react';
import { Send, Terminal } from 'lucide-react';
import ArcReactor from '../components/ArcReactor.jsx';
import { DeepSleepScene, WakeBloom, TypewriterLine } from '../components/CinematicOverlays.jsx';
import { useJasperStore } from '../stores/useJasperStore.js';
import { speakText } from '../hooks/useVoice.js';

/**
 * CommandCenter — the cinematic sleeping-to-blossom experience.
 *
 *  • NO manual mic button, NO random capsules. The mic listens continuously
 *    in the background (Continuous Ambient Listening) — always, silently.
 *
 *  • The Deep Sleep : pitch black + one tiny blue dot breathing at the bottom.
 *  • Pre-wake       : a clap → the dot flashes + a precise beam shoots up.
 *  • The Awakening  : "يلا نبدأ" / a facing gaze / a clap → the light mass
 *                     rises (0.5s), detonates in a white-sky bloom + rings +
 *                     sparks, and settles as the Arc Reactor.
 *  • The Voice      : EXACTLY at the settle moment — Inhale Pulse (0.92,
 *                     150ms) → the hoarse voice speaks while the line types
 *                     itself character by character: "أهلاً بك يا سيدي."
 *
 *  • Awake state    : the reactor heart + ONE clean, integrated command line.
 *                     Everything else runs on voice and light.
 */
export default function CommandCenter() {
  const cinemaPhase = useJasperStore((s) => s.cinemaPhase);
  const inhale = useJasperStore((s) => s.inhale);
  const voiceState = useJasperStore((s) => s.voiceState);
  const voiceLive = useJasperStore((s) => s.voiceLive);
  const liveLine = useJasperStore((s) => s.liveLine);
  const activeJobs = useJasperStore((s) => s.activeJobs);
  const lang = useJasperStore((s) => s.lang);
  const [input, setInput] = useState('');

  // ── The cinematic phases render as full-screen scenes ──
  if (cinemaPhase === 'sleep' || cinemaPhase === 'prewake') return <DeepSleepScene />;
  if (cinemaPhase === 'rising' || cinemaPhase === 'bloom') return <WakeBloom />;

  // ── Awake: the reactor heart + one clean command line ──
  const send = async (e) => {
    e?.preventDefault();
    const clean = input.trim();
    if (!clean) return;
    setInput('');
    const reply = await useJasperStore.getState().sendChat(clean);
    if (reply) speakText(String(reply).slice(0, 160), lang);
  };

  return (
    <div className="h-[calc(100vh-104px)] flex flex-col items-center justify-center gap-6 px-4 py-4 overflow-hidden">
      {/* ── The heart: the Arc Reactor (with the Inhale Pulse) ── */}
      <div className="relative">
        <ArcReactor
          size="min(46vw, 38vh, 400px)"
          talking={voiceState === 'speaking' || activeJobs.length > 0}
          inhale={inhale}
        />
      </div>

      {/* ── The spoken line, typed live with the voice ── */}
      <TypewriterLine text={liveLine} active={voiceLive} />

      {/* ── ONE clean, integrated command line — the rest is voice & light ── */}
      <div className="mb-2 flex justify-center"><VoiceEnrollCapsule /></div>
      <form onSubmit={send} className="w-full max-w-xl">
        <div className="flex items-center gap-2.5 px-4 py-3 rounded-xl border border-zinc-800 bg-black/60 backdrop-blur-md transition focus-within:border-[var(--jasper-accent)]/70 focus-within:shadow-[0_0_18px_var(--jasper-glow)]">
          <Terminal className="w-4 h-4 accent-text shrink-0" />
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={lang === 'ar' ? 'اكتب أمرك…' : 'Type your command…'}
            className="flex-1 bg-transparent outline-none text-sm text-zinc-100 placeholder:text-zinc-600"
            aria-label={lang === 'ar' ? 'سطر الأمر' : 'command line'}
          />
          <button
            type="submit"
            title={lang === 'ar' ? 'إرسال' : 'Send'}
            className="p-1.5 rounded-lg border border-[var(--jasper-accent)]/50 accent-text hover:bg-[var(--jasper-accent)]/15 transition"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
}
