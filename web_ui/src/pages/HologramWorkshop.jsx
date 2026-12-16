/**
 * HologramWorkshop.jsx — CINEMATIC SPATIAL 3D WORKSHOP (full-viewport dimension).
 *
 * RESPONSIBILITY SPLIT (important pattern):
 *   - THIS FILE   = UI state (React) + floating HUD telemetry overlays.
 *   - workshopEngine.js = all Three.js work (imperative, no React).
 *
 * SPATIAL ARCHITECTURE:
 *   - NO boxed modal, NO side panels. The Three.js viewport IS the screen:
 *     100vw × 100vh, transparent void, bursting out of the Arc Reactor core
 *     (the burst/collapse choreography lives in App.jsx via framer-motion).
 *   - Sleek, minimal floating HUD telemetry (pointer-events: none except the
 *     dismiss pill) so the model stays the hero.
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
import { WorkshopEngine } from '../lib/workshopEngine.js';
import { useJasperStore } from '../stores/useJasperStore.js';
import { gestureBus } from '../lib/gestureBus.js';

export default function HologramWorkshop() {
  const mountRef = useRef(null);
  const engineRef = useRef(null);
  const lang = useJasperStore((s) => s.lang);
  const ar = lang === 'ar';

  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null); // part highlight (engine-side only)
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

    // 2) Pull the newest REAL .stl from the server workspace (with fallback).
    let cancelled = false;
    (async () => {
      const { apiUrl, apiKey, addToast } = useJasperStore.getState();
      const arNow = useJasperStore.getState().lang === 'ar';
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
        setModelSrc({ name: stl.name, live: true, parts: res.parts });
        addToast('success', arNow ? `مجسم حقيقي: ${stl.name}` : `Real CAD model: ${stl.name}`);
      } catch {
        if (cancelled) return;
        setModelSrc({ name: arNow ? 'HOLO·SUIT (افتراضي)' : 'HOLO·SUIT (fallback)', live: false });
        addToast('info', arNow ? 'السيرفر مش متاح — مجسم افتراضي' : 'Server unavailable — fallback hologram');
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

  return (
    <div className="w-screen h-screen relative overflow-hidden bg-transparent select-none">
      {/* ───────── 3D viewport — the ENTIRE spatial dimension ───────── */}
      <div ref={mountRef} className="absolute inset-0 cursor-grab active:cursor-grabbing" />

      {error && (
        <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-danger">
          ⚠ 3D engine unavailable: {error}
        </div>
      )}

      {loading && !error && (
        <div className="pointer-events-none absolute inset-x-0 top-16 flex justify-center">
          <span className="flex items-center gap-2 px-3 py-1 rounded-full bg-black/70 border border-[var(--jasper-accent)]/40 text-[10px] accent-text">
            <span className="w-3 h-3 rounded-full border border-[var(--jasper-accent)] border-t-transparent animate-spin" />
            {ar ? 'جارٍ تحميل المجسم الحقيقي…' : 'Loading real CAD model…'}
          </span>
        </div>
      )}

      {/* ───────── TOP-LEFT · spatial badge (glowing pulse + CAD model name) ───────── */}
      <div className="pointer-events-none absolute top-4 left-4 flex flex-col gap-1.5">
        <div
          className="flex items-center gap-2 px-3 py-1.5 rounded-full border border-[var(--jasper-accent)]/40 bg-black/50 backdrop-blur-md"
          style={{ boxShadow: '0 0 18px rgba(0,217,255,0.18), inset 0 0 12px rgba(0,217,255,0.06)' }}
        >
          <span
            className="w-2 h-2 rounded-full bg-[var(--jasper-accent)] animate-pulse"
            style={{ boxShadow: '0 0 10px var(--jasper-glow), 0 0 20px var(--jasper-glow)' }}
          />
          <span className="font-hud text-[10px] tracking-[0.3em] text-arc/90 whitespace-nowrap">
            SPATIAL HOLOGRAPHIC WORKSHOP · 3D REAL-TIME
          </span>
        </div>
        <div className="flex items-center gap-2 pl-1">
          {modelSrc?.live && (
            <span className="flex items-center gap-1 px-2 py-0.5 rounded-full border border-emerald-500/50 text-emerald-300 bg-emerald-500/10 text-[9px] tracking-wider">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              {ar ? 'CAD حقيقي' : 'REAL CAD'}
            </span>
          )}
          <span dir="ltr" className="font-hud text-[10px] tracking-[0.2em] text-zinc-400">
            {modelSrc?.name || 'HOLO·SUIT'}
          </span>
        </div>
      </div>

      {/* ───────── TOP-RIGHT · sleek glass dismiss pill ───────── */}
      <button
        type="button"
        onClick={() => useJasperStore.getState().closeHologram()}
        title={ar ? 'إغلاق الورشة (أو قل "خلاص كلوز")' : 'Dismiss (or say "خلاص كلوز")'}
        className="absolute top-4 right-4 flex items-center gap-2 px-4 py-2 rounded-full border border-white/15 bg-white/5 backdrop-blur-xl text-[11px] tracking-[0.15em] text-zinc-200 hover:bg-white/10 hover:border-[var(--jasper-accent)]/60 hover:text-white transition-all duration-300"
        style={{ boxShadow: '0 4px 24px rgba(0,0,0,0.45), inset 0 1px 0 rgba(255,255,255,0.08)' }}
      >
        <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" style={{ boxShadow: '0 0 8px var(--jasper-glow)' }} />
        <span dir="rtl" className="font-semibold">خلاص كلوز</span>
        <span className="text-zinc-500">·</span>
        <span className="font-hud">DISMISS</span>
      </button>

      {/* ───────── BOTTOM-LEFT · minimal gesture guide ───────── */}
      <div className="pointer-events-none absolute bottom-4 left-4 flex items-center gap-2 px-3 py-1.5 rounded-full border border-white/10 bg-black/40 backdrop-blur-md">
        <span className="font-hud text-[9px] tracking-[0.25em] text-zinc-400 whitespace-nowrap">
          Drag: rotate · Scroll: zoom · Palm: disassemble
        </span>
      </div>

      {/* ───────── BOTTOM-CENTER · voice prompt hint ───────── */}
      <div className="pointer-events-none absolute bottom-4 inset-x-0 flex justify-center">
        <div
          className="flex items-center gap-2 px-4 py-1.5 rounded-full border border-[var(--jasper-accent)]/30 bg-black/40 backdrop-blur-md"
          style={{ boxShadow: '0 0 14px rgba(0,217,255,0.12)' }}
        >
          <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" style={{ boxShadow: '0 0 8px var(--jasper-glow)' }} />
          <span className="text-[10px] tracking-[0.12em] text-zinc-300 whitespace-nowrap">
            Say <span dir="rtl" className="font-semibold text-arc">"خلاص كلوز"</span> to collapse into reactor core
          </span>
        </div>
      </div>
    </div>
  );
}
