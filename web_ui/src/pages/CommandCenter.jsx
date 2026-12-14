import { useRef, useEffect, useState } from 'react';
import { Send, Terminal, Fingerprint } from 'lucide-react';
import ArcReactor from '../components/ArcReactor.jsx';
import { DeepSleepScene, WakeBloom, TypewriterLine } from '../components/CinematicOverlays.jsx';
import { useJasperStore } from '../stores/useJasperStore.js';
import { speakText, enrollVoiceprint } from '../hooks/useVoice.js';

function VoiceEnrollCapsule() {
  const { lang, voiceEnrolled, setVoiceEnrolled, addToast } = useJasperStore();
  const [recording, setRecording] = useState(false);
  const [progress, setProgress] = useState(0);

  if (voiceEnrolled === true) {
    return (
      <div className="flex items-center gap-1.5 text-xs text-emerald-300 border border-emerald-500/50 bg-emerald-500/15 rounded-lg px-3.5 py-1.5 shadow-[0_0_15px_rgba(0,255,136,0.3)]">
        <Fingerprint className="w-4 h-4" />
        <span>{lang === 'ar' ? '✅ بصمة يوسف مفعّلة وحصرية' : 'Youssef voiceprint active'}</span>
      </div>
    );
  }

  const startEnroll = async () => {
    if (recording) return;
    setRecording(true);
    setProgress(0);
    try {
      await enrollVoiceprint({ seconds: 4, onProgress: setProgress });
      setVoiceEnrolled(true);
      addToast('success', lang === 'ar' ? 'تم تسجيل البصمة بنجاح — قفل الصوت مفعّل!' : 'Voiceprint enrolled!');
    } catch (e) {
      addToast('error', lang === 'ar' ? `فشل التسجيل: ${e.message}` : `Enroll failed: ${e.message}`);
    } finally {
      setRecording(false);
    }
  };

  return (
    <button
      type="button"
      onClick={startEnroll}
      disabled={recording}
      className="flex items-center gap-2 text-xs text-black font-bold bg-[var(--jasper-accent)] border border-[var(--jasper-glow)] rounded-lg px-4 py-2 hover:opacity-90 transition shadow-[0_0_25px_var(--jasper-glow)] cursor-pointer disabled:opacity-50 animate-pulse mb-3"
    >
      <Fingerprint className="w-4 h-4" />
      <span>
        {recording
          ? (lang === 'ar' ? `جاري تسجيل بصمتك… ${Math.round(progress * 100)}%` : `Recording… ${Math.round(progress * 100)}%`)
          : (lang === 'ar' ? '🎙️ اضغط هنا لتسجيل بصمتك الصوتية (4 ثواني)' : 'Record your voiceprint (4s)')}
      </span>
    </button>
  );
}

export default function CommandCenter() {
  const cinemaPhase = useJasperStore((s) => s.cinemaPhase);
  const inhale = useJasperStore((s) => s.inhale);
  const voiceState = useJasperStore((s) => s.voiceState);
  const voiceLive = useJasperStore((s) => s.voiceLive);
  const liveLine = useJasperStore((s) => s.liveLine);
  const activeJobs = useJasperStore((s) => s.activeJobs);
  const lang = useJasperStore((s) => s.lang);
  const [input, setInput] = useState('');

  if (cinemaPhase === 'sleep' || cinemaPhase === 'prewake') return <DeepSleepScene />;
  if (cinemaPhase === 'rising' || cinemaPhase === 'bloom') return <WakeBloom />;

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
      <div className="relative">
        <ArcReactor
          size="min(46vw, 38vh, 400px)"
          talking={voiceState === 'speaking' || activeJobs.length > 0}
          inhale={inhale}
        />
      </div>

      <TypewriterLine text={liveLine} active={voiceLive} />

      <div className="flex flex-col items-center w-full max-w-xl">
        <VoiceEnrollCapsule />
        <form onSubmit={send} className="w-full">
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
    </div>
  );
}
