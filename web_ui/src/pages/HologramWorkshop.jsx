import { useEffect, useRef, useState } from 'react';
import { WorkshopEngine } from '../lib/workshopEngine.js';
import { useJasperStore } from '../stores/useJasperStore.js';
import { gestureBus } from '../lib/gestureBus.js';

export default function HologramWorkshop() {
  const lang = useJasperStore((s) => s.lang);
  const mountRef = useRef(null);
  const engineRef = useRef(null);
  const lastLoadedRef = useRef({ relpath: '', mtime: 0 });
  const prevVisionRef = useRef(null);
  const fetchAndLoadRef = useRef(null);

  const visionActive = useJasperStore((s) => s.visionActive);
  const setVisionActive = useJasperStore((s) => s.setVisionActive);
  const activeJobsLen = useJasperStore((s) => s.activeJobs.length);

  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [models, setModels] = useState([]);
  const [modelSrc, setModelSrc] = useState(null);
  const [eye, setEye] = useState(null);

  async function runEngineeringEye(stl) {
    try {
      const { apiUrl, apiKey } = useJasperStore.getState();
      const r = await fetch(
        `${apiUrl}/api/workspace/evaluate?path=${encodeURIComponent(stl.relpath)}`,
        { headers: { 'x-jasper-key': apiKey } }
      );
      if (!r.ok) return;
      const d = await r.json();
      if (d.ok && d.metrics) setEye({ ...d.metrics, relpath: stl.relpath });
    } catch {}
  }

  async function loadStlWithAuth(stl) {
    const engine = engineRef.current;
    if (!engine || !stl) return;
    const { apiUrl, apiKey, addToast } = useJasperStore.getState();
    const dl = `${apiUrl}/api/workspace/models/download?path=${encodeURIComponent(stl.relpath)}`;
    const dlRes = await fetch(dl, { headers: { 'x-jasper-key': apiKey } });
    if (!dlRes.ok) throw new Error(`Download failed (${dlRes.status})`);
    const blob = await dlRes.blob();
    const blobUrl = URL.createObjectURL(blob);
    try {
      const res = await engine.loadSTL(blobUrl, stl.name);
      lastLoadedRef.current = { relpath: stl.relpath, mtime: stl.mtime || 0 };
      setModelSrc({ name: stl.name, relpath: stl.relpath, live: true, parts: res.parts });
      addToast('success', `CAD loaded: ${stl.name}`);
      runEngineeringEye(stl);
    } finally {
      URL.revokeObjectURL(blobUrl);
    }
  }

  useEffect(() => {
    if (typeof window !== 'undefined' && window.innerWidth >= 768) {
      const cur = useJasperStore.getState().visionActive;
      prevVisionRef.current = cur;
      if (!cur) setVisionActive(true);
  
  // WebSocket live hot-reload for parametric CAD updates
  useEffect(() => {
    const ws = useJasperStore.getState().wsRef;
    if (!ws) return;
    const handleMsg = (e) => {
      try {
        const d = JSON.parse(e.data);
        if (d.type === 'cad_updated' && engineRef.current) {
          const { apiUrl, apiKey, addToast } = useJasperStore.getState();
          const dl = `${apiUrl}/api/workspace/models/download?path=${encodeURIComponent(d.asset)}`;
          engineRef.current.loadSTL(dl, d.asset).then(() => {
            addToast('success', lang === 'ar' ? `تم تحديث المجسم حيّاً: ${d.asset}` : `Live CAD updated: ${d.asset}`);
          }).catch(() => {});
        }
      } catch {}
    };
    ws.addEventListener('message', handleMsg);
    return () => { ws.removeEventListener('message', handleMsg); };
  }, [lang]);

    return () => {
        if (prevVisionRef.current === false) {
          useJasperStore.getState().setVisionActive(false);
        }
      };
    }
    return undefined;
  }, [setVisionActive]);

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

    let cancelled = false;
    async function fetchAndLoad(force = false) {
      const { apiUrl, apiKey } = useJasperStore.getState();
      try {
        if (!apiUrl) throw new Error('no api');
        const r = await fetch(`${apiUrl}/api/workspace/models`, { headers: { 'x-jasper-key': apiKey } });
        if (!r.ok) throw new Error('models unavailable');
        const d = await r.json();
        const stls = (d.models || []).filter((m) => m.is_stl && !String(m.relpath).includes('/history/'));
        if (cancelled) return;
        setModels(stls);
        const newest = stls[0];
        if (!newest) throw new Error('no stl');
        const changed = newest.relpath !== lastLoadedRef.current.relpath || (newest.mtime || 0) > lastLoadedRef.current.mtime;
        if (force || changed) {
          await loadStlWithAuth(newest);
        }
      } catch {
        if (cancelled) return;
        if (!lastLoadedRef.current.relpath) {
          setModelSrc({ name: 'MARK · HOLO-FRAME', live: false });
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    fetchAndLoadRef.current = fetchAndLoad;
    fetchAndLoad(true);
    const iv = setInterval(() => fetchAndLoad(false), 4500);

    return () => {
      cancelled = true;
      clearInterval(iv);
      fetchAndLoadRef.current = null;
      engine.dispose();
      engineRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (activeJobsLen === 0) {
      fetchAndLoadRef.current?.(false);
    }
  }, [activeJobsLen]);

  useEffect(() => {
    const off = gestureBus.on((g) => {
      const e = engineRef.current;
      if (!e) return;
      if (g.type === 'pinch_drag') {
        e.rotateBy(g.dx * 5.0);
      } else if (g.type === 'spread') {
        e.zoomBy(1 - g.delta * 1.3);
      } else if (g.type === 'open_palm') {
        const on = e.toggleExplode();
        useJasperStore.getState().addToast('info', on ? 'Disassembled' : 'Assembled');
      }
    });
    return off;
  }, []);

  useEffect(() => engineRef.current?.setSelected(selected), [selected]);

  return (
    <div className="w-screen h-screen relative overflow-hidden bg-[#020509] select-none">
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
            Loading real CAD model...
          </span>
        </div>
      )}

      <div className="absolute top-4 left-4 flex flex-col gap-1.5 z-10">
        <div
          className="pointer-events-none flex items-center gap-2 px-3 py-1.5 rounded-full border border-[var(--jasper-accent)]/40 bg-black/55 backdrop-blur-md"
          style={{ boxShadow: '0 0 18px rgba(0,217,255,0.18), inset 0 0 12px rgba(0,217,255,0.06)' }}
        >
          <span
            className="w-2 h-2 rounded-full bg-[var(--jasper-accent)] animate-pulse"
            style={{ boxShadow: '0 0 10px var(--jasper-glow), 0 0 20px var(--jasper-glow)' }}
          />
          <span className="font-hud text-[10px] tracking-[0.3em] text-arc/90 whitespace-nowrap">
            SPATIAL HOLOGRAPHIC WORKSPACE · 3D REAL-TIME
          </span>
        </div>
        <div className="flex items-center gap-2 pl-1">
          {modelSrc?.live && (
            <span className="pointer-events-none flex items-center gap-1 px-2 py-0.5 rounded-full border border-emerald-500/50 text-emerald-300 bg-emerald-500/10 text-[9px] tracking-wider">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              REAL CAD
            </span>
          )}
          {models.length > 0 ? (
            <select
              value={modelSrc?.relpath || ''}
              onChange={async (e) => {
                const chosen = models.find((m) => m.relpath === e.target.value);
                if (chosen) {
                  setLoading(true);
                  try { await loadStlWithAuth(chosen); } catch {}
                  setLoading(false);
                }
              }}
              className="font-hud text-[10px] tracking-[0.12em] text-zinc-200 bg-black/75 border border-white/15 rounded-full px-3 py-1 backdrop-blur-md focus:outline-none focus:border-[var(--jasper-accent)]"
            >
              {models.map((m) => (
                <option key={m.relpath} value={m.relpath} className="bg-zinc-950 text-zinc-100">
                  {m.name}
                </option>
              ))}
            </select>
          ) : (
            <span dir="ltr" className="pointer-events-none font-hud text-[10px] tracking-[0.2em] text-zinc-400">
              {modelSrc?.name || 'MARK · HOLO-FRAME'}
            </span>
          )}
        </div>
      </div>

      <div className="absolute top-4 right-4 flex items-center gap-2 z-10">
        <button
          type="button"
          onClick={() => setVisionActive(!visionActive)}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-full border backdrop-blur-xl text-[11px] tracking-[0.12em] transition-all duration-300 ${
            visionActive
              ? 'border-emerald-400/60 bg-emerald-500/15 text-emerald-200'
              : 'border-white/15 bg-white/5 text-zinc-400 hover:text-white'
          }`}
          title="Toggle hidden camera air-hand control"
        >
          <span className={`w-1.5 h-1.5 rounded-full ${visionActive ? 'bg-emerald-400 animate-pulse' : 'bg-zinc-500'}`} />
          <span className="font-hud">{visionActive ? 'HANDS: ON' : 'HANDS: OFF'}</span>
        </button>

        <button
          type="button"
          onClick={() => useJasperStore.getState().closeHologram()}
          title='Close Workspace (or say "Close")'
          className="flex items-center gap-2 px-4 py-2 rounded-full border border-white/15 bg-white/5 backdrop-blur-xl text-[11px] tracking-[0.15em] text-zinc-200 hover:bg-white/10 hover:border-[var(--jasper-accent)]/60 hover:text-white transition-all duration-300"
          style={{ boxShadow: '0 4px 24px rgba(0,0,0,0.45), inset 0 1px 0 rgba(255,255,255,0.08)' }}
        >
          <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" style={{ boxShadow: '0 0 8px var(--jasper-glow)' }} />
          <span className="font-hud">CLOSE</span>
        </button>
      </div>

      <div className="pointer-events-none absolute bottom-4 left-4 flex items-center gap-2 px-3 py-1.5 rounded-full border border-white/10 bg-black/40 backdrop-blur-md">
        <span className="font-hud text-[9px] tracking-[0.22em] text-zinc-400 whitespace-nowrap">
          Pinch / Drag: rotate · 2-Hand Spread / Scroll: zoom · Palm: disassemble
        </span>
      </div>

      {eye && eye.relpath === modelSrc?.relpath && (
        <div
          className="absolute bottom-4 right-4 z-10 w-[240px] rounded-2xl border border-[var(--jasper-accent)]/40 bg-black/70 backdrop-blur-xl p-3.5"
          style={{ boxShadow: '0 0 22px rgba(0,217,255,0.16), inset 0 0 14px rgba(0,217,255,0.05)' }}
        >
          <div className="flex items-center gap-1.5 mb-2">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" style={{ boxShadow: '0 0 8px var(--jasper-glow)' }} />
            <span className="font-hud text-[9px] tracking-[0.28em] text-arc/90">PROACTIVE ENGINEERING EYE</span>
          </div>
          <div className="space-y-1 text-[10px] text-zinc-300" dir="ltr">
            <div className="flex justify-between gap-2">
              <span className="text-zinc-500">Bounding volume</span>
              <span className="text-zinc-100 tabular-nums">{eye.bbox_mm?.[0]}×{eye.bbox_mm?.[1]}×{eye.bbox_mm?.[2]} mm</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-zinc-500">Centre of mass</span>
              <span className="text-zinc-100 tabular-nums">({eye.com_mm?.[0]}, {eye.com_mm?.[1]}, {eye.com_mm?.[2]}) mm</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-zinc-500">Est. mass</span>
              <span className="text-zinc-100 tabular-nums">{eye.mass_g} g</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-zinc-500">Static safety factor</span>
              <span className="text-emerald-300 tabular-nums">{eye.safety_factor}×</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-zinc-500">Watertight</span>
              <span className={eye.watertight ? 'text-emerald-300' : 'text-amber-300'}>{eye.watertight ? 'YES' : 'NO'}</span>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-relaxed text-zinc-400 italic border-t border-white/10 pt-2">
            {eye.debrief}
          </p>
        </div>
      )}

      <div className="pointer-events-none absolute bottom-4 inset-x-0 flex justify-center">
        <div
          className="flex items-center gap-2 px-4 py-1.5 rounded-full border border-[var(--jasper-accent)]/30 bg-black/40 backdrop-blur-md"
          style={{ boxShadow: '0 0 14px rgba(0,217,255,0.12)' }}
        >
          <span className="w-1.5 h-1.5 rounded-full bg-[var(--jasper-accent)] animate-pulse" style={{ boxShadow: '0 0 8px var(--jasper-glow)' }} />
          <span className="text-[10px] tracking-[0.12em] text-zinc-300 whitespace-nowrap">
            Say <span className="font-semibold text-arc">"Close"</span> or double-click reactor to collapse into core
          </span>
        </div>
      </div>
    </div>
  );
}
