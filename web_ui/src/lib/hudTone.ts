/**
 * hudTone.ts — tiny Web Audio HUD tones (ping / wake / error).
 *
 * Lives in its OWN module (no store, no voice engine) so BOTH the store and
 * useVoice.ts can import it without any circular dependency.
 */
let toneCtx: AudioContext | null = null;

export type ToneKind = 'ping' | 'wake' | 'error';

export function playHudTone(kind: ToneKind = 'ping'): void {
  if (typeof window === 'undefined') return;
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctx) return;
  if (!toneCtx) toneCtx = new Ctx();
  const ctx = toneCtx;
  if (ctx.state === 'suspended') ctx.resume().catch(() => {});
  const presets: Record<ToneKind, { f: number; d: number; g: number; type: OscillatorType }> = {
    ping: { f: 880, d: 0.08, g: 0.05, type: 'sine' },
    wake: { f: 520, d: 0.25, g: 0.08, type: 'triangle' },
    error: { f: 180, d: 0.3, g: 0.08, type: 'sawtooth' },
  };
  const p = presets[kind] || presets.ping;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = p.type;
  osc.frequency.value = p.f;
  gain.gain.setValueAtTime(0.0001, ctx.currentTime);
  gain.gain.exponentialRampToValueAtTime(p.g, ctx.currentTime + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + p.d);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start();
  osc.stop(ctx.currentTime + p.d + 0.05);
}
