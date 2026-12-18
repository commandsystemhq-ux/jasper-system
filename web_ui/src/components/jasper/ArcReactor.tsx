/**
 * ArcReactor.jsx — The glowing Arc Reactor core.
 *
 * WHY SVG + CSS (not canvas/three):
 *  - Resolution-independent, crisp at any size.
 *  - Animations run on the compositor (transform/opacity only) → 60fps, ~0% JS.
 *  - Zero dependencies; it renders instantly on the landing screen.
 *
 * ANATOMY (outside → in):
 *   1. outer glow halo        (blurred radial gradient)
 *   2. rotating tick ring     (60 ticks, slow clockwise)
 *   3. counter-rotating ring  (dashed, slow anti-clockwise)
 *   4. 10 coil segments       (the iconic Mark-I trapezoids)
 *   5. inner ring + core      (white-hot centre, pulsing)
 *
 * LIVE AUDIO SYNC:
 *  - `audioBus.level` (0..1) is driven by a Web Audio API AnalyserNode in
 *    useVoice.js while TTS / mic audio is flowing.
 *  - A tiny rAF loop writes it straight to the DOM (no React re-renders):
 *      core cluster  → scale 1 + level·0.30
 *      halo          → opacity 0.70 + level·0.55
 *      coils         → cyan drop-shadow bloom
 *      dashed ring   → stroke opacity
 *  - The idle heartbeat is the `arcpulse` keyframe from tailwind.config.js.
 *    When `talking` is true it switches to `.reactor-talking` (fast pulse).
 *
 * @param {object} props
 * @param {number|string} [props.size=260] CSS size of the square SVG.
 * @param {boolean} [props.animated=true] Disable for static thumbnails.
 * @param {boolean} [props.talking=false] Jasper is speaking → fast pulse.
 * @param {boolean} [props.inhale=false] Inhale Pulse: contract to 0.92 for
 *        150ms right before the voice, then spring back with a glow.
 */
import { useEffect, useMemo, useRef } from 'react';
import { audioBus } from '../../hooks/useVoice';

const polar = (r: number, deg: number, c = 100): [number, number] => {
  const a = (deg - 90) * (Math.PI / 180);
  return [c + r * Math.cos(a), c + r * Math.sin(a)];
};

/** Builds an annular sector path (a "coil" trapezoid) between two radii. */
function sectorPath(rIn: number, rOut: number, startDeg: number, endDeg: number): string {
  const [x1, y1] = polar(rOut, startDeg);
  const [x2, y2] = polar(rOut, endDeg);
  const [x3, y3] = polar(rIn, endDeg);
  const [x4, y4] = polar(rIn, startDeg);
  return `M${x1} ${y1} A${rOut} ${rOut} 0 0 1 ${x2} ${y2} L${x3} ${y3} A${rIn} ${rIn} 0 0 0 ${x4} ${y4} Z`;
}

const PARTICLES = 6;

// State ring colours (the precise visual pulse on the reactor ring):
//   Cyan = listening · Violet = thinking · Gold = JARVIS speaking
const STATE_COLORS = { listening: '#00d9ff', thinking: '#aa00ff', speaking: '#ffaa00', idle: '#00d9ff' };

interface ArcReactorProps {
  size?: number | string;
  animated?: boolean;
  talking?: boolean;
  inhale?: boolean;
  voiceState?: string;
}

export default function ArcReactor({
  size = 260,
  animated = true,
  talking = false,
  inhale = false,
  voiceState = 'idle',
}: ArcReactorProps) {
  const stateColor = STATE_COLORS[voiceState as keyof typeof STATE_COLORS] || STATE_COLORS.idle;
  const dim = typeof size === 'number' ? `${size}px` : size;
  const haloRef = useRef<SVGCircleElement>(null);
  const coreRef = useRef<SVGGElement>(null);
  const coilsRef = useRef<SVGGElement>(null);
  const dashedRef = useRef<SVGCircleElement>(null);

  // Computed once: 10 coils with a 6° gap between them.
  const coils = useMemo(
    () =>
      Array.from({ length: 10 }, (_, i) => sectorPath(46, 66, i * 36 + 3, i * 36 + 33)),
    [],
  );
  // 60 tick marks; every 5th is longer for a "gauge" feel.
  const ticks = useMemo(
    () =>
      Array.from({ length: 60 }, (_, i) => {
        const long = i % 5 === 0;
        const [x1, y1] = polar(94, i * 6);
        const [x2, y2] = polar(long ? 86 : 90, i * 6);
        return { x1, y1, x2, y2, long };
      }),
    [],
  );

  // ── Live audio sync: real frequencies → core/rings expand & glow ──────────
  useEffect(() => {
    if (!animated) return undefined;
    let raf = 0;
    let last = -1;
    const tick = () => {
      const l = audioBus.level;
      if (l !== last) {
        last = l;
        if (haloRef.current) haloRef.current.style.opacity = (0.7 + l * 0.55).toFixed(3);
        if (coreRef.current) coreRef.current.style.transform = `scale(${(1 + l * 0.3).toFixed(3)})`;
        if (coilsRef.current) coilsRef.current.style.filter = `drop-shadow(0 0 ${(2 + l * 14).toFixed(1)}px rgba(0,217,255,${(0.35 + l * 0.6).toFixed(2)}))`;
        if (dashedRef.current) dashedRef.current.style.strokeOpacity = (0.55 + l * 0.45).toFixed(3);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [animated]);

  return (
    // Inhale Pulse wrapper: contracts to 0.92 (150ms) before the voice, then
    // springs back with a slight overshoot as the audio starts. Kept on a
    // separate wrapper so it never fights the arcpulse keyframe transform.
    <div
      style={{
        transform: inhale ? 'scale(0.92)' : 'scale(1)',
        transition: 'transform 140ms cubic-bezier(0.34, 1.56, 0.64, 1)',
      }}
    >
    <div
      className={`relative ${talking ? 'reactor-talking' : animated ? 'animate-arcpulse' : ''}`}
      style={{ width: size, height: size, '--orbit-r': `calc(${dim} * 0.4)` } as React.CSSProperties}
      role="img"
      aria-label="Arc Reactor"
    >
      <svg viewBox="0 0 200 200" width="100%" height="100%">
        <defs>
          <radialGradient id="arc-halo" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#00d9ff" stopOpacity="0.55" />
            <stop offset="60%" stopColor="#00d9ff" stopOpacity="0.12" />
            <stop offset="100%" stopColor="#00d9ff" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="arc-core" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="45%" stopColor="#bff6ff" />
            <stop offset="100%" stopColor="#00d9ff" />
          </radialGradient>
          <filter id="arc-blur" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="3" />
          </filter>
        </defs>

        {/* 1. halo (audio-driven opacity) */}
        <circle ref={haloRef} cx="100" cy="100" r="100" fill="url(#arc-halo)" />

        {/* 0. state ring — Cyan=listening · Violet=thinking · Gold=speaking */}
        <circle
          cx="100" cy="100" r="97" fill="none"
          stroke={stateColor} strokeWidth="1.8"
          opacity={voiceState === 'idle' ? 0.3 : 0.95}
          style={{ filter: `drop-shadow(0 0 7px ${stateColor})`, transition: 'stroke 320ms ease, opacity 320ms ease' }}
        />

        {/* 2. tick ring (clockwise) */}
        <g
          className={animated ? 'animate-spin-slow' : ''}
          style={{ transformOrigin: '100px 100px' }}
          stroke="#00d9ff"
          strokeLinecap="round"
        >
          {ticks.map((t, i) => (
            <line
              key={i}
              x1={t.x1}
              y1={t.y1}
              x2={t.x2}
              y2={t.y2}
              strokeWidth={t.long ? 1.6 : 0.8}
              opacity={t.long ? 0.95 : 0.5}
            />
          ))}
        </g>

        {/* 3. dashed ring (anti-clockwise, audio-driven opacity) */}
        <circle
          ref={dashedRef}
          className={animated ? 'animate-spin-rev' : ''}
          style={{ transformOrigin: '100px 100px' }}
          cx="100"
          cy="100"
          r="78"
          fill="none"
          stroke="#00d9ff"
          strokeOpacity="0.7"
          strokeWidth="1.2"
          strokeDasharray="2 6 18 6"
        />

        {/* 4. coils: blurred copy underneath = bloom, crisp copy on top (audio bloom) */}
        <g fill="#00d9ff" filter="url(#arc-blur)" opacity="0.7">
          {coils.map((d, i) => (
            <path key={`b${i}`} d={d} />
          ))}
        </g>
        <g ref={coilsRef} fill="#0a3b46" stroke="#7df3ff" strokeWidth="1">
          {coils.map((d, i) => (
            <path key={`c${i}`} d={d} />
          ))}
        </g>

        {/* 5. inner ring + core (audio-driven scale) */}
        <g ref={coreRef} style={{ transformOrigin: '100px 100px' }}>
          <circle cx="100" cy="100" r="40" fill="none" stroke="#00d9ff" strokeWidth="2" />
          <circle cx="100" cy="100" r="34" fill="#031c22" stroke="#7df3ff" strokeWidth="0.8" />
          <circle cx="100" cy="100" r="26" fill="url(#arc-core)" filter="url(#arc-blur)" opacity="0.9" />
          <circle cx="100" cy="100" r="20" fill="url(#arc-core)" />
          <polygon
            points="100,86 112,107 88,107"
            fill="none"
            stroke="#00d9ff"
            strokeWidth="1.2"
            opacity="0.8"
          />
        </g>
      </svg>

      {/* Orbiting sparks (pure CSS). Evenly spaced via negative animation-delay. */}
      {animated &&
        Array.from({ length: PARTICLES }, (_, i) => (
          <span
            key={i}
            className="arc-particle"
            style={{ animationDelay: `${-(i * 4) / PARTICLES}s` }}
            aria-hidden="true"
          />
        ))}
    </div>
    </div>
  );
}
