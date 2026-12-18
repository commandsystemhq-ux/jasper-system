import { useJasperStore } from '../../stores/useJasperStore';

/**
 * DeepSleepScene — "The Deep Sleep" (cinemaPhase: sleep | prewake).
 *
 *  • sleep   : the screen is pitch black, ZERO elements — only a tiny blue dot
 *              at the bottom edge, breathing very slowly (4s cycle).
 *  • prewake : a clap was caught → the dot flashes and a precise vertical beam
 *              shoots up the whole screen as a readiness signal.
 *
 *  The dot is also clickable (a manual "clap") so the sequence is testable.
 */
export default function DeepSleepScene() {
  const prewake = useJasperStore((s) => s.cinemaPhase === 'prewake');
  return (
    <div className="fixed inset-0 z-[100] bg-black overflow-hidden select-none">
      {/* Quick manual wake button on the bottom left — no clapping needed */}
      <button
        type="button"
        onClick={() => useJasperStore.getState().triggerWake('manual')}
        className="absolute bottom-6 left-6 z-50 flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[var(--jasper-accent)]/60 bg-black/90 text-xs accent-text hover:bg-[var(--jasper-accent)]/25 transition shadow-[0_0_20px_var(--jasper-glow)] cursor-pointer font-bold"
        title="Instant Wake"
      >
        <span>⚡ Instant Wake</span>
      </button>
      {/* Pre-wake beam: a 2px vertical ray from the dot to the top of the screen */}
      {prewake && (
        <div
          className="absolute left-1/2 -translate-x-1/2 bottom-3 w-[2px] origin-bottom"
          style={{ height: 'calc(100vh - 20px)', animation: 'beamUp 0.6s cubic-bezier(0.16, 1, 0.3, 1) forwards' }}
          aria-hidden="true"
        >
          <div
            className="w-full h-full"
            style={{
              background: 'linear-gradient(to top, rgba(0,217,255,0.95), rgba(125,243,255,0.55) 45%, rgba(125,243,255,0.12) 80%, transparent 98%)',
              boxShadow: '0 0 16px rgba(0,217,255,0.8), 0 0 40px rgba(0,217,255,0.35)',
            }}
          />
        </div>
      )}

      {/* The single living element: a tiny blue dot at the bottom edge */}
      <div className="absolute left-1/2 bottom-2 -translate-x-1/2">
        <button
          type="button"
          aria-label="wake"
          title="clap"
          onClick={() => useJasperStore.getState().triggerClap()}
          className="block w-2 h-2 rounded-full cursor-pointer"
          style={{
            background: '#00d9ff',
            boxShadow: '0 0 10px #00d9ff, 0 0 28px rgba(0,217,255,0.6)',
            animation: prewake ? 'dotFlash 0.5s ease-in-out infinite' : 'sleepPulse 4s ease-in-out infinite',
          }}
        />
      </div>
    </div>
  );
}
