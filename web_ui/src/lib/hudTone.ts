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

/* ─────────────────────────────────────────────────────────────────────────
 * Gate 2.3 — system audio identity (100% local, pure Web Audio API):
 *   • playStartupChime(): a rich multi-harmonic boot chord, played ONCE on
 *     audio unlock / wake. Stacked fifths (D3·A3·D4·F#4·A4) swell in over
 *     ~1.6 s and decay gently — a "reactor online" signature.
 *   • setIdleHum(active): an ultra-subtle ambient drone (peak gain 0.015)
 *     that fades cleanly to 0 when speaking / asleep, so silence stays pure.
 * ───────────────────────────────────────────────────────────────────────── */

let chimePlayed = false;
export function playStartupChime(): void {
  if (typeof window === 'undefined' || chimePlayed) return;
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctx) return;
  if (!toneCtx) toneCtx = new Ctx();
  const ctx = toneCtx;
  // Only mark as played AFTER the context is actually running — never while suspended.
  if (ctx.state === 'suspended') {
    ctx.resume().then(() => { chimePlayed = true; }).catch(() => {});
    return; // bail out — don't schedule oscillators on a suspended context
  }
  chimePlayed = true;
  const t0 = ctx.currentTime + 0.02;
  // [freq Hz, start offset s, peak gain, waveform]
  const chord: Array<[number, number, number, OscillatorType]> = [
    [146.83, 0.0, 0.05, 'sine'],      // D3 — deep foundation
    [220.0, 0.12, 0.042, 'sine'],     // A3 — fifth
    [293.66, 0.26, 0.036, 'triangle'],// D4 — octave swell
    [369.99, 0.42, 0.026, 'sine'],    // F#4 — major third shimmer
    [440.0, 0.58, 0.02, 'sine'],      // A4 — top harmonic bloom
  ];
  for (const [f, off, peak, type] of chord) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.value = f;
    const t = t0 + off;
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(peak, t + 0.09);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 1.6);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(t);
    osc.stop(t + 1.75);
  }
}

let humOsc: OscillatorNode | null = null;
let humGain: GainNode | null = null;
/** Ultra-subtle ambient drone. active=true fades it up to ~0.015, false fades to 0. */
export function setIdleHum(active: boolean): void {
  if (typeof window === 'undefined') return;
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctx) return;
  if (!toneCtx) toneCtx = new Ctx();
  const ctx = toneCtx;
  if (ctx.state === 'suspended') ctx.resume().catch(() => {});
  const now = ctx.currentTime;
  if (active) {
    if (humOsc) return; // already humming
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    const lfo = ctx.createOscillator(); // slow 0.1 Hz breathing on the gain
    const lfoGain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.value = 55; // low A — barely-there room tone
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(0.015, now + 1.4);
    lfo.type = 'sine';
    lfo.frequency.value = 0.1;
    lfoGain.gain.value = 0.004;
    lfo.connect(lfoGain);
    lfoGain.connect(gain.gain);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    lfo.start();
    humOsc = osc;
    humGain = gain;
  } else if (humOsc && humGain) {
    const osc = humOsc;
    const gain = humGain;
    humOsc = null;
    humGain = null;
    gain.gain.cancelScheduledValues(now);
    gain.gain.setValueAtTime(Math.max(gain.gain.value, 0.0001), now);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.9);
    try { osc.stop(now + 1.0); } catch { /* already stopped */ }
  }
}
