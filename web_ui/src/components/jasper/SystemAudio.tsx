import { useEffect, useRef } from 'react';
import { useJasperStore } from '../../stores/useJasperStore';
import { playStartupChime, setIdleHum } from '../../lib/hudTone';

/**
 * SystemAudio — Gate 2.3 (100% local Web Audio, zero assets).
 *
 *  • playStartupChime(): rich multi-harmonic boot chord, fired ONCE on the
 *    first wake (audio unlock happens on the user gesture that wakes the HUD).
 *  • setIdleHum(active): ultra-subtle ~0.015-gain ambient drone while
 *    isAwake && voiceState === 'idle'; fades cleanly to 0 when speaking,
 *    thinking, or asleep.
 *
 * Renders nothing — a pure side-effect component mounted once in CommandCenter.
 */
export default function SystemAudio() {
  const isAwake = useJasperStore((s) => s.isAwake);
  const voiceState = useJasperStore((s) => s.voiceState);
  const unlockedRef = useRef(false);

  // One-time audio unlock on first user gesture (pointerdown or keydown).
  useEffect(() => {
    if (unlockedRef.current) return;
    const unlock = () => {
      if (unlockedRef.current) return;
      unlockedRef.current = true;
      // Resume any suspended AudioContext on the first gesture.
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (Ctx) {
        try {
          const probe = new Ctx();
          if (probe.state === 'suspended') probe.resume().catch(() => {});
        } catch { /* noop */ }
      }
      // Now that the context is unlocked, fire the boot chord.
      try { playStartupChime(); } catch { /* noop */ }
    };
    window.addEventListener('pointerdown', unlock, { once: true });
    window.addEventListener('keydown', unlock, { once: true });
    return () => {
      window.removeEventListener('pointerdown', unlock);
      window.removeEventListener('keydown', unlock);
    };
  }, []);

  // Boot chord once on wake / audio unlock.
  useEffect(() => {
    if (isAwake && unlockedRef.current) {
      try { playStartupChime(); } catch { /* audio blocked until gesture */ }
    }
  }, [isAwake]);

  // Ambient drone only while awake AND silent.
  useEffect(() => {
    const hum = isAwake && voiceState === 'idle';
    try { setIdleHum(hum); } catch { /* no audio context yet */ }
    return () => { /* keep the drone alive across renders */ };
  }, [isAwake, voiceState]);

  // Fade the drone out on unmount (navigating away = silence).
  useEffect(() => () => { try { setIdleHum(false); } catch { /* noop */ } }, []);

  return null;
}