import { useMemo } from 'react';
import { motion } from 'framer-motion';
import { useJasperStore } from '../../stores/useJasperStore';
import ArcReactor from '../jasper/ArcReactor';

/**
 * WakeBloom — "The Awakening" (cinemaPhase: rising | bloom).
 *
 *  • rising : the light mass rises from the bottom to the centre in 0.5s,
 *             accelerating (ease-in) — a pure kinetic pull upward.
 *  • bloom  : it detonates into a white-sky Light Bloom + 3 expanding rings
 *             + 14 light sparks, while the Arc Reactor settles into the
 *             centre. At t=1400ms the store flips to 'awake' and the hoarse
 *             voice + typewriter line start EXACTLY as the reactor lands.
 */
export default function WakeBloom() {
  const phase = useJasperStore((s) => s.cinemaPhase);
  const rising = phase === 'rising';
  const blooming = phase === 'bloom';

  const sparks = useMemo(
    () =>
      Array.from({ length: 14 }, (_, i) => {
        const a = (i / 14) * Math.PI * 2 + (i % 3) * 0.21;
        const dist = 130 + (i % 5) * 48;
        return {
          x: Math.cos(a) * dist,
          y: Math.sin(a) * dist,
          d: 0.5 + (i % 4) * 0.08,
          s: 3 + (i % 3) * 2,
        };
      }),
    []
  );

  return (
    <div className="fixed inset-0 z-[100] bg-black overflow-hidden flex items-center justify-center select-none">
      {/* ── rising: the light mass climbs bottom → centre (0.5s, accelerating) ── */}
      {rising && (
        <motion.div
          initial={{ y: '55vh', scale: 0.45, opacity: 0.9 }}
          animate={{ y: 0, scale: 1, opacity: 1 }}
          transition={{ duration: 0.5, ease: [0.55, 0.055, 0.68, 0.53] }}
          className="w-24 h-24 rounded-full"
          style={{
            background: 'radial-gradient(circle, #ffffff 0%, #bff6ff 35%, #00d9ff 70%, transparent 100%)',
            boxShadow: '0 0 60px rgba(0,217,255,0.9), 0 0 140px rgba(0,217,255,0.5)',
          }}
        />
      )}

      {/* ── bloom: the light explosion + the reactor settling ── */}
      {blooming && (
        <>
          {/* white-sky Light Bloom */}
          <motion.div
            initial={{ scale: 0.2, opacity: 1 }}
            animate={{ scale: 3.4, opacity: 0 }}
            transition={{ duration: 0.9, ease: 'easeOut' }}
            className="absolute w-64 h-64 rounded-full"
            style={{
              background:
                'radial-gradient(circle, rgba(255,255,255,0.95) 0%, rgba(125,243,255,0.8) 30%, rgba(0,217,255,0.35) 60%, transparent 75%)',
            }}
          />
          {/* expanding rings */}
          {[0, 1, 2].map((i) => (
            <motion.div
              key={i}
              initial={{ scale: 0.1, opacity: 0.9 }}
              animate={{ scale: 4 + i * 0.8, opacity: 0 }}
              transition={{ duration: 0.8 + i * 0.15, delay: i * 0.08, ease: 'easeOut' }}
              className="absolute w-40 h-40 rounded-full border-2"
              style={{ borderColor: 'rgba(125,243,255,0.8)', boxShadow: '0 0 20px rgba(0,217,255,0.6)' }}
            />
          ))}
          {/* light sparks */}
          {sparks.map((sp, i) => (
            <motion.span
              key={i}
              initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
              animate={{ x: sp.x, y: sp.y, opacity: 0, scale: 0.2 }}
              transition={{ duration: sp.d, ease: 'easeOut' }}
              className="absolute rounded-full"
              style={{ width: sp.s, height: sp.s, background: '#bff6ff', boxShadow: '0 0 10px #00d9ff' }}
            />
          ))}
          {/* the Arc Reactor settles into the centre */}
          <motion.div
            initial={{ scale: 1.25, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ duration: 0.5, delay: 0.35, ease: [0.16, 1, 0.3, 1] }}
          >
            <ArcReactor size={280} talking={false} />
          </motion.div>
        </>
      )}
    </div>
  );
}
