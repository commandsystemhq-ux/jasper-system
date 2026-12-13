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
import { MODELS, PAINTS, WorkshopEngine } from '../lib/workshopEngine.js';

/** Small toggle button with proper aria state. */
function Toggle({ on, onClick, children }) {
  return (
    <button type="button" className="hud-btn w-full text-left" data-active={on} aria-pressed={on} onClick={onClick}>
      <span className="mr-2">{on ? '◉' : '○'}</span>
      {children}
    </button>
  );
}

export default function HologramWorkshop() {
  const mountRef = useRef(null);
  const engineRef = useRef(null);

  const [error, setError] = useState(null);
  const [model, setModel] = useState('suit');
  const [paint, setPaint] = useState('classic');
  const [xray, setXray] = useState(false);
  const [explode, setExplode] = useState(0); // 0..1, driven by slider AND the Disassemble button
  const [autoRotate, setAutoRotate] = useState(true);
  const [parts, setParts] = useState([]);
  const [selected, setSelected] = useState(null);

  // 1) Create / dispose the engine (once).
  useEffect(() => {
    let engine;
    try {
      engine = new WorkshopEngine(mountRef.current, { onSelect: setSelected });
    } catch (e) {
      setError(e?.message || 'WebGL is not available in this browser.');
      return undefined;
    }
    engineRef.current = engine;
    return () => {
      engine.dispose();
      engineRef.current = null;
    };
  }, []);

  // 2) Push UI state into the engine. Order matters: the model must exist before paint.
  useEffect(() => {
    const e = engineRef.current;
    if (!e) return;
    e.setModel(model);
    setParts(e.listParts());
    setSelected(null);
  }, [model, error]);
  useEffect(() => engineRef.current?.setPaint(paint), [paint, model]);
  useEffect(() => engineRef.current?.setXray(xray), [xray]);
  useEffect(() => engineRef.current?.setExplode(explode), [explode]);
  useEffect(() => engineRef.current?.setAutoRotate(autoRotate), [autoRotate]);
  useEffect(() => engineRef.current?.setSelected(selected), [selected]);

  const info = selected ? engineRef.current?.getPartInfo(selected) : null;
  const disassembled = explode > 0.5;

  return (
    <div className="grid h-full min-h-[560px] grid-cols-1 gap-3 p-3 lg:grid-cols-[250px_1fr_260px]">
      {/* ───────── Controls ───────── */}
      <aside className="flex flex-col gap-3 overflow-auto">
        <HudPanel title="Model">
          <div className="grid grid-cols-2 gap-2">
            {Object.entries(MODELS).map(([id, m]) => (
              <button key={id} type="button" className="hud-btn" data-active={model === id} onClick={() => setModel(id)}>
                {m.label}
              </button>
            ))}
          </div>
        </HudPanel>

        <HudPanel title="Modes">
          <div className="flex flex-col gap-2">
            <Toggle on={xray} onClick={() => setXray((v) => !v)}>
              X-Ray
            </Toggle>
            <Toggle on={disassembled} onClick={() => setExplode(disassembled ? 0 : 1)}>
              Disassemble
            </Toggle>
            <Toggle on={autoRotate} onClick={() => setAutoRotate((v) => !v)}>
              Auto-rotate
            </Toggle>
          </div>
          <label className="mt-3 block text-[10px] uppercase tracking-widest text-arc/70">
            Explode {Math.round(explode * 100)}%
            <input
              type="range"
              min="0"
              max="1"
              step="0.01"
              value={explode}
              onChange={(e) => setExplode(parseFloat(e.target.value))}
              className="mt-1 w-full accent-arc"
            />
          </label>
          <button type="button" className="hud-btn mt-3 w-full" onClick={() => engineRef.current?.resetCamera()}>
            ⟲ Reset view
          </button>
        </HudPanel>

        <HudPanel title="Paint">
          <div className="flex flex-col gap-2">
            {Object.entries(PAINTS).map(([id, p]) => (
              <button
                key={id}
                type="button"
                className="hud-btn flex items-center gap-2 text-left"
                data-active={paint === id}
                onClick={() => setPaint(id)}
              >
                <span
                  className="inline-block h-3 w-3 border border-white/40"
                  style={{ background: p.swatch }}
                  aria-hidden="true"
                />
                {p.label}
              </button>
            ))}
          </div>
        </HudPanel>
      </aside>

      {/* ───────── 3D viewport ───────── */}
      <section className="hud-panel relative min-h-[360px] overflow-hidden !p-0">
        <div ref={mountRef} className="absolute inset-0 cursor-grab active:cursor-grabbing" />
        {error && (
          <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-danger">
            ⚠ 3D engine unavailable: {error}
          </div>
        )}
        <div className="pointer-events-none absolute bottom-2 left-3 text-[10px] uppercase tracking-widest text-arc/60">
          Drag: rotate · Wheel: zoom · Right-drag: pan · Click: select part
        </div>
        <div className="pointer-events-none absolute right-3 top-2 font-hud text-[10px] tracking-[0.3em] text-arc/70">
          HOLO·{MODELS[model].label.toUpperCase()}
        </div>
      </section>

      {/* ───────── Parts list + inspector ───────── */}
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
            <p className="text-xs text-arc/60">Click a part in the viewport or list.</p>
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
