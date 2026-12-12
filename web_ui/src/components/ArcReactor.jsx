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
 * The idle heartbeat is the `arcpulse` keyframe from tailwind.config.js.
 * When `talking` is true it switches to `.reactor-talking` (fast pulse, see
 * styles/index.css). 6 `.stark-particle` sparks orbit the core; their radius
 * is driven by the `--orbit-r` CSS variable so it scales with `size`.
 *
 * @param {object} props
 * @param {number|string} [props.size=260] CSS size of the square SVG.
 * @param {boolean} [props.animated=true] Disable for static thumbnails.
 * @param {boolean} [props.talking=false] Jasper is speaking → fast pulse.
 */
import { useMemo } from 'react';

const polar = (r, deg, c = 100) => {
  const a = (deg - 90) * (Math.PI / 180);
  return [c + r * Math.cos(a), c + r * Math.sin(a)];
};

/** Builds an annular sector path (a "coil" trapezoid) between two radii. */
function sectorPath(rIn, rOut, startDeg, endDeg) {
  const [x1, y1] = polar(rOut, startDeg);
  const [x2, y2] = polar(rOut, endDeg);
  const [x3, y3] = polar(rIn, endDeg);
  const [x4, y4] = polar(rIn, startDeg);
  return `M${x1} ${y1} A${rOut} ${rOut} 0 0 1 ${x2} ${y2} L${x3} ${y3} A${rIn} ${rIn} 0 0 0 ${x4} ${y4} Z`;
}

const PARTICLES = 6;

export default function ArcReactor({ size = 260, animated = true, talking = false }) {
  const dim = typeof size === 'number' ? `${size}px` : size;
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

  return (
    <div
      className={`relative ${talking ? 'reactor-talking' : animated ? 'animate-arcpulse' : ''}`}
      style={{ width: size, height: size, '--orbit-r': `calc(${dim} * 0.4)` }}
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

        {/* 1. halo */}
        <circle cx="100" cy="100" r="100" fill="url(#arc-halo)" />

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

        {/* 3. dashed ring (anti-clockwise) */}
        <circle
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

        {/* 4. coils: blurred copy underneath = bloom, crisp copy on top */}
        <g fill="#00d9ff" filter="url(#arc-blur)" opacity="0.7">
          {coils.map((d, i) => (
            <path key={`b${i}`} d={d} />
          ))}
        </g>
        <g fill="#0a3b46" stroke="#7df3ff" strokeWidth="1">
          {coils.map((d, i) => (
            <path key={`c${i}`} d={d} />
          ))}
        </g>

        {/* 5. inner ring + core */}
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
      </svg>

      {/* Orbiting sparks (pure CSS). Evenly spaced via negative animation-delay. */}
      {animated &&
        Array.from({ length: PARTICLES }, (_, i) => (
          <span
            key={i}
            className="stark-particle"
            style={{ animationDelay: `${-(i * 4) / PARTICLES}s` }}
            aria-hidden="true"
          />
        ))}
    </div>
  );
}
