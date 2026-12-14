/**
 * HologramWorkshop.jsx — Interactive 3D workshop (Suit / Arc Reactor).
 *
 * RESPONSIBILITY SPLIT (important pattern):
 *   - THIS FILE   = UI state (React) + controls panel.
 *   - workshopEngine.js = all Three.js work (imperative, no React).
 *
 * DATA FLOW:   UI state ──useEffect──▶ engine.setXxx()      (React → 3D)
 *              engine.onSelect ───────▶ setSelected()        (3D → React)
 *
 * The engine is created exactly once (empty dependency array) and disposed on
 * unmount. StrictMode mounts effects twice in dev; because cleanup disposes the
 * first engine, no WebGL context leaks.
 */
import { useEffect, useRef, useState } from 'react';
import HudPanel from '../components/HudPanel.jsx';
import { WorkshopEngine } from '../lib/workshopEngine.js';

export default function HologramWorkshop() {
  const mountRef = useRef(null);
  const engineRef = useRef(null);

  const [error, setError] = useState(null);
  const [parts, setParts] = useState([]);
  const [selected, setSelected] = useState(null);

  // 1) Create / dispose the engine (once). Read-only: auto-rotate, no manual controls.
  useEffect(() => {
    let engine;
    try {
      engine = new WorkshopEngine(mountRef.current, { onSelect: setSelected });
      engine.setAutoRotate(true);
      engine.setXray(false);
      engine.setExplode(0);
    } catch (e) {
      setError(e?.message || 'WebGL is not available in this browser.');
      return undefined;
    }
    engineRef.current = engine;
    setParts(engine.listParts());
    return () => {
      engine.dispose();
      engineRef.current = null;
    };
  }, []);

  useEffect(() => engineRef.current?.setSelected(selected), [selected]);

  const info = selected ? engineRef.current?.getPartInfo(selected) : null;

  return (
    <div className="grid h-full min-h-[560px] grid-cols-1 gap-3 p-3 lg:grid-cols-[1fr_260px]">
      {/* ───────── 3D viewport (read-only hologram, auto-rotating) ───────── */}
      <section className="hud-panel relative min-h-[360px] overflow-hidden !p-0">
        <div ref={mountRef} className="absolute inset-0 cursor-grab active:cursor-grabbing" />
        {error && (
          <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-danger">
            ⚠ 3D engine unavailable: {error}
          </div>
        )}
        <div className="pointer-events-none absolute bottom-2 left-3 text-[10px] uppercase tracking-widest text-arc/60">
          Drag: rotate · Wheel: zoom · Click: inspect part
        </div>
        <div className="pointer-events-none absolute right-3 top-2 font-hud text-[10px] tracking-[0.3em] text-arc/70">
          HOLO·SUIT
        </div>
      </section>

      {/* ───────── Parts inspector (read-only) ───────── */}
      <aside className="flex min-h-0 flex-col gap-3">
        <HudPanel title="Inspector">
          {info ? (
            <dl className="space-y-1 text-xs">
              <div>
                <dt className="text-arc/60">Part</dt>
                <dd className="font-hud text-sm text-white">{info.name}</dd>
              </div>
              <div>
                <dt className="text-arc/60">ID</dt>
                <dd>{info.id}</dd>
              </div>
              <div>
                <dt className="text-arc/60">Home position</dt>
                <dd>[{info.home.join(', ')}]</dd>
              </div>
              <div>
                <dt className="text-arc/60">Meshes</dt>
                <dd>{info.meshes}</dd>
              </div>
            </dl>
          ) : (
            <p className="text-xs text-arc/60">Click a part in the viewport to inspect.</p>
          )}
        </HudPanel>

        <HudPanel title={`Parts (${parts.length})`} className="min-h-0 flex-1 overflow-auto">
          <ul className="space-y-1">
            {parts.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  onClick={() => setSelected(p.id === selected ? null : p.id)}
                  className={`w-full border px-2 py-1 text-left text-xs transition hover:bg-arc/10 ${
                    p.id === selected ? 'border-arc bg-arc/20 text-white' : 'border-transparent text-arc-glow/80'
                  }`}
                >
                  {p.name}
                </button>
              </li>
            ))}
          </ul>
        </HudPanel>
      </aside>
    </div>
  );
}
