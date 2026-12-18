import { useState } from 'react';
import type { ReactNode } from 'react';
import { Lock, ShieldCheck } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';

const UNLOCK_KEY = 'jasper_unlocked';

/**
 * ProtectedRoute — optional PIN / passphrase gate.
 *
 * NON-BLOCKING BY DEFAULT: if the store's `lockPin` is empty (the default),
 * children render immediately — normal visits and Playwright stay smooth.
 *
 * Once Sir sets a lock PIN (Settings → Security), this route shows a PIN pad.
 * Entering the correct PIN sets a session flag so the rest of the browsing
 * session stays unlocked; a wrong PIN shakes and re-prompts.
 */
export default function ProtectedRoute({ children }: { children: ReactNode }) {
  const lockPin = useJasperStore((s) => s.lockPin);
  const [entered, setEntered] = useState('');
  const [error, setError] = useState(false);

  // Unlocked by default (no PIN configured) → pass through.
  if (!lockPin) return <>{children}</>;

  // Already unlocked this session → pass through.
  if (typeof sessionStorage !== 'undefined' && sessionStorage.getItem(UNLOCK_KEY) === '1') return <>{children}</>;

  const submit = () => {
    if (entered === lockPin) {
      try {
        sessionStorage.setItem(UNLOCK_KEY, '1');
      } catch {
        /* ignore */
      }
      setError(false);
      setEntered('');
    } else {
      setError(true);
      setEntered('');
    }
  };

  return (
    <div className="fixed inset-0 z-[9999] bg-[#0a0a0a] flex flex-col items-center justify-center gap-6 p-6">
      <div className="w-16 h-16 rounded-full border border-[var(--jasper-accent)]/60 flex items-center justify-center hud-glow">
        <Lock className="w-7 h-7 accent-text" />
      </div>
      <div className="text-center">
        <div className="text-sm tracking-[0.3em] accent-text font-semibold">ACCESS RESTRICTED</div>
        <div className="mt-1 text-[11px] text-zinc-500 tracking-wider">Enter your PIN to continue, Sir</div>
      </div>
      <input
        autoFocus
        type="password"
        inputMode="numeric"
        value={entered}
        onChange={(e) => {
          setEntered(e.target.value);
          setError(false);
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') submit();
        }}
        placeholder="••••"
        className="w-48 text-center text-2xl tracking-[0.5em] bg-black border border-zinc-700 rounded-lg py-3 text-white outline-none focus:border-[var(--jasper-accent)]"
      />
      {error && <div className="text-xs text-rose-400 tracking-wider">Incorrect PIN — try again</div>}
      <button
        onClick={submit}
        className="flex items-center gap-2 px-6 py-2.5 rounded-lg bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text text-sm font-semibold hover:bg-[var(--jasper-accent)]/30 transition"
      >
        <ShieldCheck className="w-4 h-4" /> Unlock
      </button>
    </div>
  );
}
