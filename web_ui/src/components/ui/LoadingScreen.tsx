import { useMemo } from 'react';

/**
 * LoadingScreen — the Arc Reactor boot loader.
 *
 * Replaces the old plain CSS spinner (LoadingSpinner) with a REAL multi-ring
 * rotating Arc Reactor:
 *   • three concentric toothed rings spinning at different speeds/directions
 *     (reactorSpin keyframe, transform-only → 60fps compositor)
 *   • a glowing core that breathes (corePulse)
 *   • a soft outer halo
 *
 * Pure SVG + CSS. Zero JS per frame. Crisp at any size.
 */
export default function LoadingScreen({ label = 'INITIALIZING…' }: { label?: string }) {
  const teeth = useMemo(() => Array.from({ length: 12 }, (_, i) => i * 30), []);
  const ticks = useMemo(() => Array.from({ length: 60 }, (_, i) => i * 6), []);

  return (
    <div className="fixed inset-0 z-[9999] bg-[#0a0a0a] flex flex-col items-center justify-center gap-8 select-none">
      <div className="relative w-56 h-56">
        {/* outer halo */}
        <div
          className="absolute inset-0 rounded-full"
          style={{
            background: 'radial-gradient(circle, rgba(0,217,255,0.28) 0%, rgba(0,217,255,0.08) 45%, transparent 70%)',
            animation: 'corePulse 2.4s ease-in-out infinite',
          }}
        />
        <svg viewBox="0 0 200 200" className="absolute inset-0 w-full h-full">
          <defs>
            <radialGradient id="lsCore" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#ffffff" />
              <stop offset="45%" stopColor="#bff6ff" />
              <stop offset="100%" stopColor="#00d9ff" />
            </radialGradient>
            <filter id="lsGlow" x="-60%" y="-60%" width="220%" height="220%">
              <feGaussianBlur stdDeviation="3.5" result="b" />
              <feMerge>
                <feMergeNode in="b" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Ring 1 — outer toothed ring (slow, clockwise) */}
          <g style={{ transformOrigin: '100px 100px', animation: 'reactorSpin 14s linear infinite' }}>
            <circle cx="100" cy="100" r="92" fill="none" stroke="#00d9ff" strokeOpacity="0.55" strokeWidth="2" />
            {teeth.map((a) => (
              <rect key={a} x="98" y="4" width="4" height="12" rx="1.5" fill="#00d9ff" fillOpacity="0.85" transform={`rotate(${a} 100 100)`} />
            ))}
          </g>

          {/* Ring 2 — tick ring (medium, counter-clockwise) */}
          <g style={{ transformOrigin: '100px 100px', animation: 'reactorSpin 9s linear infinite reverse' }}>
            <circle cx="100" cy="100" r="74" fill="none" stroke="#7df3ff" strokeOpacity="0.4" strokeWidth="1.5" />
            {ticks.map((a) => (
              <line key={a} x1="100" y1="28" x2="100" y2="34" stroke="#7df3ff" strokeOpacity="0.7" strokeWidth="1.4" transform={`rotate(${a} 100 100)`} />
            ))}
          </g>

          {/* Ring 3 — inner segmented ring (fast, clockwise) */}
          <g style={{ transformOrigin: '100px 100px', animation: 'reactorSpin 5s linear infinite' }}>
            <circle cx="100" cy="100" r="56" fill="none" stroke="#00d9ff" strokeOpacity="0.7" strokeWidth="3" strokeDasharray="22 10" />
          </g>

          {/* glowing core */}
          <circle cx="100" cy="100" r="30" fill="url(#lsCore)" filter="url(#lsGlow)" style={{ transformOrigin: '100px 100px', animation: 'corePulse 2.4s ease-in-out infinite' }} />
          <circle cx="100" cy="100" r="12" fill="#ffffff" style={{ transformOrigin: '100px 100px', animation: 'corePulse 2.4s ease-in-out infinite' }} />
        </svg>
      </div>

      <div className="text-center">
        <div className="text-sm tracking-[0.35em] text-[var(--jasper-accent)] text-glow font-semibold">{label}</div>
        <div className="mt-2 text-[10px] tracking-[0.25em] text-zinc-600">ARC REACTOR ONLINE</div>
      </div>
    </div>
  );
}
