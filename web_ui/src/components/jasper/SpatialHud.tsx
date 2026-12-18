import { Component, useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Cpu, MemoryStick, Shield, Radio, Terminal } from 'lucide-react';
import { audioBus, getAudioSpectrum } from '../../hooks/useVoice';
import { useJasperStore, HOLOGRAMS } from '../../stores/useJasperStore';

/**
 * AudioSpectrumRing — the 360° living spectrum that wraps the Arc Reactor.
 * Canvas @ 60fps: 96 radial bars whose length is driven by the REAL Web Audio
 * frequency data (JARVIS's voice + Youssef's mic) with a gentle idle breathing
 * wave underneath, so the ring is ALWAYS alive and swells with the audio.
 */
export function AudioSpectrumRing() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const RES = 560; // internal resolution (scaled responsively via CSS)
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = RES * dpr;
    canvas.height = RES * dpr;
    ctx.scale(dpr, dpr);
    const cx = RES / 2;
    const cy = RES / 2;
    const baseR = RES * 0.36;
    const BARS = 96;
    let raf = 0;
    let t = 0;
    let smooth = new Float32Array(BARS);
    const draw = () => {
      raf = requestAnimationFrame(draw);
      t += 0.016;
      const accent = (getComputedStyle(document.documentElement).getPropertyValue('--jasper-accent') || '#00d9ff').trim();
      const level = audioBus.level;
      const spec = getAudioSpectrum(BARS);
      ctx.clearRect(0, 0, RES, RES);
      // faint base circle
      ctx.globalAlpha = 0.18 + level * 0.25;
      ctx.strokeStyle = accent;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR, 0, Math.PI * 2);
      ctx.stroke();
      ctx.globalAlpha = 1;
      for (let i = 0; i < BARS; i += 1) {
        const a = (i / BARS) * Math.PI * 2 - Math.PI / 2;
        const idle = 0.05 + 0.045 * Math.sin(t * 1.4 + i * 0.32) + 0.028 * Math.sin(t * 0.6 + i * 0.11);
        const target = Math.max(spec[i] || 0, idle);
        smooth[i] = smooth[i] * 0.55 + target * 0.45; // temporal smoothing
        const v = smooth[i] * (0.55 + level * 0.9);
        const len = 5 + v * (RES * 0.17);
        const x1 = cx + Math.cos(a) * baseR;
        const y1 = cy + Math.sin(a) * baseR;
        const x2 = cx + Math.cos(a) * (baseR + len);
        const y2 = cy + Math.sin(a) * (baseR + len);
        const alpha = 0.28 + v * 0.72;
        ctx.strokeStyle = accent;
        ctx.globalAlpha = alpha;
        ctx.lineWidth = 2;
        ctx.lineCap = 'round';
        ctx.shadowColor = accent;
        ctx.shadowBlur = 5 + v * 20;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
      ctx.shadowBlur = 0;
    };
    draw();
    return () => cancelAnimationFrame(raf);
  }, []);
  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 w-full h-full pointer-events-none"
      aria-hidden="true"
    />
  );
}

function arcPath(cx: number, cy: number, r: number, startDeg: number, endDeg: number): string {
  const s = ((startDeg - 90) * Math.PI) / 180;
  const e = ((endDeg - 90) * Math.PI) / 180;
  const x1 = cx + r * Math.cos(s);
  const y1 = cy + r * Math.sin(s);
  const x2 = cx + r * Math.cos(e);
  const y2 = cy + r * Math.sin(e);
  const large = endDeg - startDeg > 180 ? 1 : 0;
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

/**
 * TelemetryArcs — four live gauge arcs orbiting the reactor:
 *   L40S temp · VRAM · GPU util · Guardian pulse (Swarm/Security/Skills/Memory).
 * Pure SVG (compositor-friendly), recolored by the Auto-Mood accent.
 */
export function TelemetryArcs() {
  const stats = useJasperStore((s) => s.systemStats);
  const guardians = useJasperStore((s) => s.guardians);
  const gpu = stats?.gpu || {};
  const temp = gpu.temp_c;
  const vramUsed = Math.round((gpu.vram_used_mb ?? 0) / 1024);
  const vramTot = Math.round((gpu.vram_total_mb ?? 46000) / 1024);
  const vramFrac = gpu.vram_total_mb ? Math.min(1, (gpu.vram_used_mb ?? 0) / gpu.vram_total_mb) : 0.4;
  const util = gpu.util_pct;
  const activeGuardians = Object.values(guardians || {}).filter(Boolean).length;

  const items = [
    { label: 'L40S', value: temp != null ? `${temp}°C` : '—', frac: temp != null ? Math.min(1, temp / 95) : 0.3, warn: temp != null && temp >= 80, start: 18, end: 72 },
    { label: 'VRAM', value: `${vramUsed}/${vramTot}G`, frac: vramFrac, warn: false, start: 108, end: 162 },
    { label: 'GPU', value: util != null ? `${util}%` : '—', frac: util != null ? Math.min(1, util / 100) : 0.2, warn: false, start: 198, end: 252 },
    { label: 'GUARD', value: `${activeGuardians}/4`, frac: activeGuardians / 4, warn: false, start: 288, end: 342 },
  ];

  return (
    <svg viewBox="0 0 100 100" className="absolute inset-0 w-full h-full pointer-events-none" aria-hidden="true">
      {items.map((it, i) => {
        const mid = ((it.start + it.end) / 2 - 90) * (Math.PI / 180);
        const lx = 50 + 47 * Math.cos(mid);
        const ly = 50 + 47 * Math.sin(mid);
        const color = it.warn ? '#ff3366' : 'var(--jasper-accent)';
        return (
          <g key={i}>
            {/* track */}
            <path d={arcPath(50, 50, 44, it.start, it.end)} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="1.4" strokeLinecap="round" />
            {/* value */}
            <path
              d={arcPath(50, 50, 44, it.start, it.end)}
              fill="none"
              stroke={color}
              strokeWidth="1.4"
              strokeLinecap="round"
              strokeDasharray={`${(it.frac * 76).toFixed(2)} 200`}
              style={{ filter: `drop-shadow(0 0 1.5px ${it.warn ? '#ff3366' : 'var(--jasper-glow)'})`, transition: 'stroke-dasharray 600ms ease' }}
            />
            <text x={lx} y={ly - 1.5} textAnchor="middle" fontSize="3.1" fill={color} style={{ fontFamily: 'Orbitron, sans-serif', letterSpacing: '0.05em' }}>
              {it.label}
            </text>
            <text x={lx} y={ly + 2.4} textAnchor="middle" fontSize="2.7" fill="rgba(255,255,255,0.82)" style={{ fontFamily: 'monospace' }}>
              {it.value}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/**
 * HoloCard — a single floating contextual holo card (glass, glowing border).
 */
class SafeHudBoundary extends Component<{ children?: ReactNode }, { err: boolean }> {
  constructor(p: { children?: ReactNode }) {
    super(p);
    this.state = { err: false };
  }
  static getDerivedStateFromError() {
    return { err: true };
  }
  render() {
    return this.state.err ? null : this.props.children;
  }
}

interface HoloCardProps {
  side: 'left' | 'right';
  icon?: React.ComponentType<{ className?: string }>;
  title: string;
  body: string;
  tone?: 'accent' | 'warn' | 'ok';
}

export function HoloCard({ side, icon: Icon, title, body, tone = 'accent' }: HoloCardProps) {
  const toneColor = tone === 'warn' ? '#ff3366' : tone === 'ok' ? '#00ff88' : 'var(--jasper-accent)';
  return (
    <motion.div
      initial={{ opacity: 0, x: side === 'left' ? -24 : 24, scale: 0.96 }}
      animate={{ opacity: 1, x: 0, scale: 1 }}
      exit={{ opacity: 0, x: side === 'left' ? -24 : 24, scale: 0.96 }}
      transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      className="absolute top-1/2 -translate-y-1/2 w-40 sm:w-44 pointer-events-none"
      style={{ [side]: '6%' } as React.CSSProperties}
    >
      <div
        className="rounded-xl border bg-black/55 backdrop-blur-md p-3"
        style={{ borderColor: `${toneColor}66`, boxShadow: `0 0 22px ${toneColor}33, inset 0 0 18px ${toneColor}11` }}
      >
        <div className="flex items-center gap-1.5 mb-1.5" style={{ color: toneColor }}>
          {Icon && <Icon className="w-3.5 h-3.5" />}
          <span className="text-[9px] uppercase tracking-[0.22em]" style={{ fontFamily: 'Orbitron, sans-serif' }}>{title}</span>
        </div>
        <div className="text-[11px] text-zinc-200 leading-relaxed font-mono" dir="ltr">{body}</div>
      </div>
    </motion.div>
  );
}

/**
 * HoloCards — contextual floating cards on the sides of the reactor.
 * They appear softly when code / memory / security / data is on screen and
 * fade out automatically once the moment passes.
 */
export function HoloCards() {
  const activeJobs = useJasperStore((s) => s.activeJobs);
  const activeOverlay = useJasperStore((s) => s.activeOverlay);
  const voiceState = useJasperStore((s) => s.voiceState);
  const heardText = useJasperStore((s) => s.heardText);
  const lang = useJasperStore((s) => s.lang);
  const ar = lang === 'ar';

  const running = activeJobs[0];
  const heardFresh = Boolean(heardText);
  const overlay = activeOverlay && HOLOGRAMS[activeOverlay];

  return (
    <AnimatePresence>
      {running && (
        <motion.div
          key="left-exec"
          initial={{ opacity: 0, x: -24, scale: 0.96 }}
          animate={{ opacity: 1, x: 0, scale: 1 }}
          exit={{ opacity: 0, x: -24, scale: 0.96 }}
          transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
          className="absolute top-1/2 -translate-y-1/2 w-44 pointer-events-auto"
          style={{ left: '6%' }}
        >
          <div
            className="rounded-xl border bg-black/75 backdrop-blur-md p-3"
            style={{ borderColor: 'rgba(0,217,255,0.45)', boxShadow: '0 0 22px rgba(0,217,255,0.22)' }}
          >
            <div className="flex items-center justify-between gap-1.5 mb-1.5 text-[var(--jasper-accent)]">
              <div className="flex items-center gap-1.5">
                <Terminal className="w-3.5 h-3.5" />
                <span className="text-[9px] uppercase tracking-[0.22em]" style={{ fontFamily: 'Orbitron, sans-serif' }}>
                  LIVE EXEC
                </span>
              </div>
              <button
                type="button"
                onClick={async () => {
                  const { apiUrl, apiKey } = useJasperStore.getState();
                  if (!apiUrl || !running?.id) return;
                  try {
                    await fetch(`${apiUrl}/api/jobs/${running.id}/cancel`, {
                      method: 'POST',
                      headers: { 'x-jasper-key': apiKey },
                    });
                  } catch {}
                }}
                className="px-1.5 py-0.5 rounded bg-rose-500/20 border border-rose-500/60 text-rose-300 text-[9px] font-bold hover:bg-rose-500/40 transition"
                title="Stop running job immediately"
              >
                STOP
              </button>
            </div>
            <div className="text-[11px] text-zinc-200 leading-relaxed font-mono" dir="ltr">
              {`${running.last_tool || 'agent'} · ${running.step_count || 0} steps`}
            </div>
          </div>
        </motion.div>
      )}
      {!running && voiceState === 'thinking' && (
        <HoloCard
          key="left-think"
          side="left"
          icon={Cpu}
          title={ar ? 'معالجة' : 'PROCESSING'}
          body={ar ? 'العقل يفكّر…' : 'brain is thinking…'}
          tone="accent"
        />
      )}
      {heardFresh && (
        <HoloCard
          key="right-heard"
          side="right"
          icon={Radio}
          title="HEARD · SIR ✦"
          body={heardText.slice(0, 64)}
          tone="ok"
        />
      )}
      {!heardFresh && overlay && (
        <HoloCard
          key="right-holo"
          side="right"
          icon={Shield}
          title={ar ? 'هولوغرام' : 'HOLOGRAM'}
          body={overlay.label[ar ? 'ar' : 'en']}
          tone="accent"
        />
      )}
      {!running && voiceState !== 'thinking' && !heardFresh && (
        <HoloCard
          key="left-mem"
          side="left"
          icon={MemoryStick}
          title={ar ? 'ذاكرة' : 'MEMORY'}
          body={ar ? 'عميقة · نشطة' : 'deep · active'}
          tone="accent"
        />
      )}
    </AnimatePresence>
  );
}

/**
 * SpatialHud — the full holo-bridge: 360° spectrum ring + telemetry arcs +
 * contextual holo cards, all orbiting the Arc Reactor (rendered as children).
 */
export function SpatialHud({ size, compact = false, children }: { size?: number | string; compact?: boolean; children?: ReactNode }) {
  return (
    <div
      className="relative shrink-0 flex items-center justify-center"
      style={{ width: size, height: size, transition: 'width 550ms cubic-bezier(0.22,1,0.36,1), height 550ms cubic-bezier(0.22,1,0.36,1)' }}
    >
      <AudioSpectrumRing />
      <TelemetryArcs />
      <div className="relative flex items-center justify-center" style={{ width: '68%', height: '68%' }}>{children}</div>
      {!compact && <SafeHudBoundary><HoloCards /></SafeHudBoundary>}
    </div>
  );
}
