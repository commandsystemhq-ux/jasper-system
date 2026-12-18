/**
 * OrbitalModules.jsx — Ring of 8 module nodes orbiting the Arc Reactor.
 *
 * LAYOUT MATH:
 *   Container is a square. Each node sits at angle θ = i·(360/N) − 90°
 *   (−90° puts node 0 at 12 o'clock). Position in PERCENT of the container:
 *       left = 50 + R·cos θ     top = 50 + R·sin θ
 *   Using percentages makes the ring fully responsive with no JS resize logic.
 *
 * The decorative rings rotate; the nodes themselves DO NOT rotate, so labels
 * stay upright and clickable (rotating clickable targets is bad UX).
 */
import { Link } from 'react-router-dom';
import { useJasperStore } from '../../stores/useJasperStore';
import { MODULES } from '../../data/modules';

const RADIUS_PCT = 41; // distance of nodes from centre, in % of container

export default function OrbitalModules({ modules = MODULES }: { modules?: typeof MODULES }) {
  const n = modules.length;
  const isAwake = useJasperStore((s) => s.isAwake);

  return (
    <div className="relative mx-auto aspect-square h-full w-full">
      {/* decorative orbit rings */}
      <div className="absolute inset-[8%] animate-spin-slow rounded-full border border-dashed border-arc/30" />
      <div className="absolute inset-[16%] animate-spin-rev rounded-full border border-arc/20" />

      {/* (Gate 2.4) NO centre reactor here — CommandCenter already renders the
          real ArcReactor at the ring's centre; duplicating it would double-glow. */}

      {/* connector spokes (SVG so lines scale with the container) */}
      <svg viewBox="0 0 100 100" className="pointer-events-none absolute inset-0 h-full w-full">
        {modules.map((_, i) => {
          const a = ((i * 360) / n - 90) * (Math.PI / 180);
          return (
            <line
              key={i}
              x1={50 + 17 * Math.cos(a)}
              y1={50 + 17 * Math.sin(a)}
              x2={50 + (RADIUS_PCT - 5) * Math.cos(a)}
              y2={50 + (RADIUS_PCT - 5) * Math.sin(a)}
              stroke="#00d9ff"
              strokeOpacity="0.25"
              strokeWidth="0.2"
              strokeDasharray="0.8 0.8"
            />
          );
        })}
      </svg>

      {/* module nodes */}
      {modules.map((m, i) => {
        const a = ((i * 360) / n - 90) * (Math.PI / 180);
        const left = 50 + RADIUS_PCT * Math.cos(a);
        const top = 50 + RADIUS_PCT * Math.sin(a);
        return (
          <Link
            key={m.id}
            to={m.path}
            title={m.label}
            style={{ left: `${left}%`, top: `${top}%`, opacity: isAwake ? 1 : 0.25, transition: 'opacity 0.6s ease' }}
            className="group absolute flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-1 outline-none transition-transform duration-300 hover:z-10 hover:scale-110"
          >
            <span
              className={`flex h-12 w-12 items-center justify-center rounded-full border bg-void/90 text-xl transition
                group-hover:scale-110 group-hover:shadow-arc group-focus-visible:shadow-arc sm:h-14 sm:w-14
                ${m.ready ? 'border-arc text-arc shadow-arc-sm' : 'border-line text-arc/50'}`}
            >
              {m.icon}
            </span>
            <span className="hud-title !text-[9px] !tracking-[0.18em] sm:!text-[10px]">{m.short}</span>
            <span className="pointer-events-none absolute top-full mt-5 hidden w-40 border border-arc/40 bg-void/95 p-2 text-center text-[10px] text-arc-glow group-hover:block group-focus-visible:block">
              <b className="font-hud text-arc">{m.label}</b>
              <br />
              {m.labelAr}
              {!m.ready && <em className="mt-1 block text-warn">— under construction —</em>}
            </span>
          </Link>
        );
      })}
    </div>
  );
}
