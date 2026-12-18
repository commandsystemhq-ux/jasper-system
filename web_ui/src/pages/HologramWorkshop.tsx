import { useEffect, useRef, useState } from 'react';
import { WorkshopEngine } from '../lib/workshopEngine';
import { useJasperStore } from '../stores/useJasperStore';
import { gestureBus } from '../lib/gestureBus';

interface PartInfo {
  id: string;
  name: string;
}

interface ModelSrc {
  name: string;
  live: boolean;
  parts?: number;
}

export default function HologramWorkshop() {
  const mountRef = useRef<HTMLDivElement>(null);
  const engineRef = useRef<WorkshopEngine | null>(null);
  const lang = useJasperStore((s) => s.lang);
  const closeHolo = useJasperStore((s) => s.closeHologram);

  const [error, setError] = useState<string | null>(null);
  const [parts, setParts] = useState<PartInfo[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [modelSrc, setModelSrc] = useState<ModelSrc | null>(null);

  // WebSocket live hot-reload for parametric CAD updates
  useEffect(() => {
    const ws = useJasperStore.getState().getWs();
    if (!ws) return;
    const handleMsg = (e: MessageEvent) => {
      try {
        const d = JSON.parse(e.data as string) as { type?: string; asset?: string };
        if (d.type === 'cad_updated' && engineRef.current && d.asset) {
          const { apiUrl, addToast } = useJasperStore.getState();
          const dl = `${apiUrl}/api/workspace/models/download?path=${encodeURIComponent(d.asset)}`;
          engineRef.current
            .loadSTL(dl, d.asset)
            .then(() => {
              addToast('success', lang === 'ar' ? `تم تحديث المجسم حيّاً: ${d.asset}` : `Live CAD updated: ${d.asset}`);
            })
            .catch(() => {});
        }
      } catch {
        /* ignore */
      }
    };
    ws.addEventListener('message', handleMsg);
    return () => {
      ws.removeEventListener('message', handleMsg);
    };
  }, [lang]);

  useEffect(() => {
    if (!mountRef.current) return;
    let engine: WorkshopEngine;
    try {
      engine = new WorkshopEngine(mountRef.current, { onSelect: setSelected });
      engine.setAutoRotate(true);
      engine.setXray(0);
      engine.setExplode(0);
      engine.setModel('suit');
    } catch (e) {
      setError((e as Error)?.message || 'WebGL is not available in this browser.');
      setLoading(false);
      return;
    }
    engineRef.current = engine;
    setParts(engine.listParts());

    let cancelled = false;
    (async () => {
      const { apiUrl, addToast } = useJasperStore.getState();
      const ar = useJasperStore.getState().lang === 'ar';
      try {
        if (!apiUrl) throw new Error('no api');
        const r = await fetch(`${apiUrl}/api/workspace/models`, { headers: { 'x-jasper-key': useJasperStore.getState().apiKey } });
        if (!r.ok) throw new Error('models unavailable');
        const d = (await r.json()) as { models?: { is_stl?: boolean; relpath?: string; name?: string }[] };
        const stl = (d.models || []).find((m) => m.is_stl);
        if (!stl) throw new Error('no stl');
        const dl = `${apiUrl}/api/workspace/models/download?path=${encodeURIComponent(stl.relpath || '')}`;
        const res = await engine.loadSTL(dl, stl.name || 'model.stl');
        if (cancelled) return;
        setParts(engine.listParts());
        setModelSrc({ name: stl.name || 'model.stl', live: true, parts: res.parts });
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

  useEffect(() => {
    const off = gestureBus.on((g) => {
      const e = engineRef.current;
      if (!e) return;
      if (g.type === 'pinch_drag') {
        e.rotateBy((g.dx as number) * 4.5);
      } else if (g.type === 'spread') {
        e.zoomBy(1 - (g.delta as number) * 1.2);
      } else if (g.type === 'open_palm') {
        const on = e.toggleExplode();
        const { addToast, lang: l } = useJasperStore.getState();
        addToast('info', on ? (l === 'ar' ? 'تفكيك' : 'Disassembled') : (l === 'ar' ? 'تجميع' : 'Assembled'));
      }
    });
    return off;
  }, []);

  useEffect(() => {
    engineRef.current?.setSelected(selected);
  }, [selected]);

  const info = selected ? engineRef.current?.getPartInfo(selected) : null;
  const ar = lang === 'ar';

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-transparent select-none">
      <div ref={mountRef} className="absolute inset-0 cursor-grab active:cursor-grabbing w-full h-full" />
      {error && (
        <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-rose-400 bg-black/80 backdrop-blur-md">
          ⚠ 3D engine unavailable: {error}
        </div>
      )}
      {loading && !error && (
        <div className="pointer-events-none absolute inset-x-0 top-6 flex justify-center z-10">
          <span className="flex items-center gap-2.5 px-4 py-1.5 rounded-full bg-black/80 border border-[var(--jasper-accent)]/50 text-xs accent-text backdrop-blur-md shadow-[0_0_20px_var(--jasper-glow)]">
            <span className="w-3.5 h-3.5 rounded-full border-2 border-[var(--jasper-accent)] border-t-transparent animate-spin" />
            {ar ? 'انبثاق المجسم الهولوجرامي من المفاعل…' : 'Emanating 3D model from reactor core…'}
          </span>
        </div>
      )}
      <div className="pointer-events-none absolute top-6 left-8 flex items-center gap-3 z-10">
        <div className="w-2.5 h-2.5 rounded-full bg-[var(--jasper-accent)] animate-pulse shadow-[0_0_12px_var(--jasper-glow)]" />
        <div>
          <h1 className="font-hud text-xs tracking-[0.28em] accent-text uppercase" style={{ fontFamily: 'Orbitron, sans-serif' }}>
            {ar ? 'الورشة الهولوجرامية ثلاثية الأبعاد' : 'SPATIAL HOLOGRAPHIC WORKSHOP'}
          </h1>
          <div className="flex items-center gap-2 mt-0.5">
            <span className="font-mono text-[10px] text-zinc-400 tracking-wider">
              {modelSrc?.name || (ar ? 'المفاعل والبدلة' : 'ARC REACTOR & SUIT')}
            </span>
            {modelSrc?.live && (
              <span className="px-2 py-0.2 rounded-full border border-emerald-500/50 text-emerald-300 bg-emerald-500/10 text-[9px] font-mono">
                REAL CAD
              </span>
            )}
          </div>
        </div>
      </div>
      <div className="absolute top-6 right-8 z-20">
        <button
          type="button"
          onClick={closeHolo}
          title={ar ? 'إغلاق الورشة' : 'Close workspace'}
          className="flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-[var(--jasper-accent)]/40 bg-black/60 text-zinc-300 hover:text-white hover:border-[var(--jasper-accent)] hover:bg-[var(--jasper-accent)]/15 transition-all text-xs font-mono backdrop-blur-md shadow-[0_0_15px_rgba(0,0,0,0.5)]"
        >
          <span className="accent-text text-sm">✕</span>
          <span>{ar ? 'خلاص كلوز (اقفل)' : 'خلاص كلوز · DISMISS'}</span>
        </button>
      </div>
      <div className="pointer-events-none absolute bottom-6 left-8 text-[11px] font-mono tracking-wider text-zinc-500 z-10 backdrop-blur-sm px-3 py-1.5 rounded-lg border border-zinc-800/60 bg-black/40">
        {ar ? 'اسحب: تدوير · بكرة: زوم · كف اليد: تفكيك وتجميع' : 'Drag: rotate · Scroll/Pinch: zoom · Palm: disassemble'}
      </div>
      <div className="pointer-events-none absolute bottom-6 right-8 text-[11px] font-mono tracking-wider text-zinc-500 z-10 backdrop-blur-sm px-3 py-1.5 rounded-lg border border-zinc-800/60 bg-black/40">
        {info ? (
          <span className="accent-text">{info.name}</span>
        ) : (
          <span>{ar ? `${parts.length} قطعة` : `${parts.length} parts`}</span>
        )}
      </div>
      <div className="pointer-events-none absolute bottom-6 inset-x-0 flex justify-center z-10">
        <span className="text-[10px] font-mono uppercase tracking-[0.25em] text-zinc-600">
          {ar ? 'قل "خلاص كلوز" لشفط الورشة داخل المفاعل' : 'Say "خلاص كلوز" to collapse into reactor core'}
        </span>
      </div>
    </div>
  );
}
