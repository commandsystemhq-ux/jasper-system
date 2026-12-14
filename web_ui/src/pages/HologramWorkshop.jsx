/**
 * HologramWorkshop.jsx — Interactive 3D workshop (Suit / Arc Reactor / REAL CAD).
 *
 * RESPONSIBILITY SPLIT (important pattern):
 *   - THIS FILE   = UI state (React) + controls panel.
 *   - workshopEngine.js = all Three.js work (imperative, no React).
 *
 * REAL CAD PIPELINE (voice-opened workshop):
 *   1. Engine boots with the built-in hologram suit (instant, offline-safe).
 *   2. GET /api/workspace/models → pick the NEWEST real .stl (is_stl: true).
 *   3. GET /api/workspace/models/download?path=… → STLLoader → real model
 *      (split into connected components → real disassemble/assemble).
 *   4. Server unavailable → graceful fallback to the built-in hologram.
 *
 * GESTURE BINDINGS (hidden camera, via gestureBus):
 *   - PINCH + drag  = rotate the model
 *   - SPREAD        = zoom in/out
 *   - OPEN PALM     = toggle disassemble / assemble
 */
import { useEffect, useRef, useState } from 'react';
import HudPanel from '../components/HudPanel.jsx';
import { WorkshopEngine } from '../lib/workshopEngine.js';
import { useJasperStore } from '../stores/useJasperStore.js';
import { gestureBus } from '../lib/gestureBus.js';

export default function HologramWorkshop() {
  const mountRef = useRef(null);
  const engineRef = useRef(null);
  const lang = useJasperStore((s) => s.lang);

  const [error, setError] = useState(null);
  const [parts, setParts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [modelSrc, setModelSrc] = useState(null); // {name, live} — real CAD vs fallback

  // 1) Create / dispose the engine (once). Built-in hologram first (instant).
  useEffect(() => {
    let engine;
    try {
      engine = new WorkshopEngine(mountRef.current, { onSelect: setSelected });
      engine.setAutoRotate(true);
      engine.setXray(false);
      engine.setExplode(0);
      engine.setModel('suit');
    } catch (e) {
      setError(e?.message || 'WebGL is not available in this browser.');
      setLoading(false);
      return undefined;
    }
    engineRef.current = engine;
    setParts(engine.listParts());

    // 2) Pull the newest REAL .stl from the server workspace (with fallback).
    let cancelled = false;
    (async () => {
      const { apiUrl, apiKey, addToast } = useJasperStore.getState();
      const ar = useJasperStore.getState().lang === 'ar';
      try {
        if (!apiUrl) throw new Error('no api');
        const r = await fetch(`${apiUrl}/api/workspace/models`, { headers: { 'x-jasper-key': apiKey } });
        if (!r.ok) throw new Error('models unavailable');
        const d = await r.json();
        const stl = (d.models || []).find((m) => m.is_stl);
        if (!stl) throw new Error('no stl');
        const dl = `${apiUrl}/api/workspace/models/download?path=${encodeURIComponent(stl.relpath)}`;
        const res = await engine.loadSTL(dl, stl.name);
        if (cancelled) return;
        setParts(engine.listParts());
        setModelSrc({ name: stl.name, live: true, parts: res.parts });
        addToast('success', ar ? `مجسم حقيقي: ${stl.name}` : `Real CAD model: ${stl.name}`);
      } catch {
        if (cancelled) return;
        setModelSrc({ name: ar ? 'HOLO·SUIT (افتراضي)' : 'HOLO·SUIT (fallback)', live: false });
        addToast('info', ar ? 'السيرفر مش متاح — مجسم افتراضي' : 'Server unavailable — fallback hologram');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      engine.dispose();
      engineRef.current = null;
    };
  }, []);

  // 3) Gesture bindings: pinch+drag = rotate · spread = zoom · open palm = disassemble
  useEffect(() => {
    const off = gestureBus.on((g) => {
      const e = engineRef.current;
      if (!e) return;
      if (g.type === 'pinch_drag') {
        e.rotateBy(g.dx * 4.5);
      } else if (g.type === 'spread') {
        e.zoomBy(1 - g.delta * 1.2);
      } else if (g.type === 'open_palm') {
        const on = e.toggleExplode();
        const { addToast, lang: l } = useJasperStore.getState();
        addToast('info', on ? (l === 'ar' ? 'تفكيك' : 'Disassembled') : (l === 'ar' ? 'تجميع' : 'Assembled'));
      }
    });
    return off;
  }, []);

  useEffect(() => engineRef.current?.setSelected(selected), [selected]);

  const info = selected ? engineRef.current?.getPartInfo(selected) : null;
  const ar = lang === 'ar';

  return (
    <div className="grid h-full min-h-[560px] grid-cols-1 gap-3 p-3 lg:grid-cols-[1fr_260px]">
      {/* ───────── 3D viewport (hologram + real CAD, gesture-controlled) ───────── */}
      <section className="hud-panel relative min-h-[360px] overflow-hidden !p-0">
        <div ref={mountRef} className="absolute inset-0 cursor-grab active:cursor-grabbing" />
        {error && (
          <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-danger">
            ⚠ 3D engine unavailable: {error}
          </div>
        )}
        {loading && !error && (
          <div className="pointer-events-none absolute inset-x-0 top-3 flex justify-center">
            <span className="flex items-center gap-2 px-3 py-1 rounded-full bg-black/70 border border-[var(--jasper-accent)]/40 text-[10px] accent-text">
              <span className="w-3 h-3 rounded-full border border-[var(--jasper-accent)] border-t-transparent animate-spin" />
              {ar ? 'جارٍ تحميل المجسم الحقيقي…' : 'Loading real CAD model…'}
            </span>
          </div>
        )}
        <div className="pointer-events-none absolute bottom-2 left-3 text-[10px] uppercase tracking-widest text-arc/60">
          {ar ? 'قرصة+سحب: لف · تباعد: زوم · كف مفتوح: تفكيك' : 'Pinch+drag: rotate · Spread: zoom · Open palm: disassemble'}
        </div>
        <div className="pointer-events-none absolute right-3 top-2 flex items-center gap-2 font-hud text-[10px] tracking-[0.3em] text-arc/70">
          {modelSrc?.live && (
            <span className="flex items-center gap-1 px-2 py-0.5 rounded-full border border-emerald-500/50 text-emerald-300 bg-emerald-500/10 tracking-normal">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              {ar ? 'CAD حقيقي' : 'REAL CAD'}
            </span>
          )}
          <span dir="ltr">{modelSrc?.name || 'HOLO·SUIT'}</span>
        </div>
      </section>

      {/* ───────── Parts inspector ───────── */}
      <aside className="flex min-h-0 flex-col gap-3">
        <HudPanel title={ar ? 'الفحص' : 'Inspector'}>
          {info ? (
            <dl className="space-y-1 text-xs">
              <div>
                <dt className="text-arc/60">{ar ? 'الجزء' : 'Part'}</dt>
                <dd className="font-hud text-sm text-white">{info.name}</dd>
              </div>
              <div>
                <dt className="text-arc/60">ID</dt>
                <dd>{info.id}</dd>
              </div>
              <div>
                <dt className="text-arc/60">{ar ? 'الموضع الأساسي' : 'Home position'}</dt>
                <dd>[{info.home.join(', ')}]</dd>
              </div>
              <div>
                <dt className="text-arc/60">{ar ? 'المشبكات' : 'Meshes'}</dt>
                <dd>{info.meshes}</dd>
              </div>
            </dl>
          ) : (
            <p className="text-xs text-arc/60">
              {ar ? 'اضغط على جزء في المشهد لفحصه.' : 'Click a part in the viewport to inspect.'}
            </p>
          )}
        </HudPanel>

        <HudPanel title={ar ? `الأجزاء (${parts.length})` : `Parts (${parts.length})`} className="min-h-0 flex-1 overflow-auto">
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
