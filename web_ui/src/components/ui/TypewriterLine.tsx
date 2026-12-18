import { useEffect, useState } from 'react';

/**
 * TypewriterLine — the spoken sentence, typed character by character.
 * Starts EXACTLY when the audio goes live (voiceLive) and stays on screen
 * after the sentence ends (the last line lingers, clean and quiet).
 */
export default function TypewriterLine({ text, active }: { text: string; active: boolean }) {
  const [shown, setShown] = useState('');
  const [n, setN] = useState(0);

  useEffect(() => {
    if (!active || !text) return undefined;
    setShown(text);
    setN(0);
    const iv = setInterval(() => {
      setN((v) => {
        if (v >= text.length) {
          clearInterval(iv);
          return v;
        }
        return v + 1;
      });
    }, 65);
    return () => clearInterval(iv);
  }, [active, text]);

  if (!shown) return null;
  const done = n >= shown.length;
  return (
    <p
      key={shown}
      translate="no"
      className="notranslate text-base sm:text-lg text-zinc-100 tracking-wide text-glow min-h-[1.75rem] text-center max-w-2xl whitespace-normal break-words mx-auto px-4"
    >
      <span>{shown.slice(0, n)}</span>
      <span className="text-[var(--jasper-accent)]" style={done ? { opacity: 0.6 } : { animation: 'caretBlink 0.8s step-end infinite' }}>
        ▌
      </span>
    </p>
  );
}
