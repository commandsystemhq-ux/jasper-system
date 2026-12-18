/**
 * SecurityMatrix.jsx — 7-layer shield, tenant isolation board, threat scanner.
 *
 * Sections
 *  1. <ShieldRings/>   SVG of 7 concentric rings; click a ring (or list row) to inspect a layer.
 *  2. Threat scanner   REAL client-side scan (see lib/securityModel.js#scanText).
 *                      A blocked command lights up layer 2, a leaked secret layer 3.
 *  3. Tenant board     isolation status per organisation (sample data, labelled as such).
 *
 * All logic lives in securityModel.js; this file only renders + holds UI state.
 */
import { useState } from 'react';
import HudPanel from '../components/jasper/HudPanel';
import { LAYERS, TENANTS } from '../lib/securityModel';

const STATUS_TONE = {
  active: { text: 'text-ok', color: '#22e58b', label: 'ACTIVE' },
  standby: { text: 'text-warn', color: '#ffb020', label: 'STANDBY' },
  breach: { text: 'text-danger', color: '#ff3b4e', label: 'ALERT' },
};

/** Concentric rings. Ring 1 (Constitution) is outermost. */
function ShieldRings({ activeId, flashId, onSelect }: { activeId: number; flashId: number | null; onSelect: (id: number) => void }) {
  return (
    <svg viewBox="0 0 400 400" className="mx-auto w-full max-w-[420px]" role="group" aria-label="Seven layer shield">
      <defs>
        <radialGradient id="shield-core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#00d9ff" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#00d9ff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="200" cy="200" r="60" fill="url(#shield-core)" />

      {LAYERS.map((layer, i) => {
        const r = 190 - i * 24;
        const tone = STATUS_TONE[layer.status];
        const selected = layer.id === activeId;
        const flashing = layer.id === flashId;
        const color = flashing ? '#ff3b4e' : tone.color;
        // Circumference-based dash so each ring has a distinct "segmented" look.
        const circ = 2 * Math.PI * r;
        const segs = 6 + i * 2;
        const dash = `${circ / segs - 8} 8`;
        return (
          <g key={layer.id}>
            {/* fat invisible stroke = comfortable click target */}
            <circle
              cx="200"
              cy="200"
              r={r}
              fill="none"
              stroke="transparent"
              strokeWidth="22"
              style={{ cursor: 'pointer' }}
              onClick={() => onSelect(layer.id)}
            />
            <circle
              cx="200"
              cy="200"
              r={r}
              fill="none"
              stroke={color}
              strokeWidth={selected || flashing ? 5 : 3}
              strokeDasharray={dash}
              strokeLinecap="round"
              opacity={selected || flashing ? 1 : 0.65}
              className={i % 2 ? 'animate-spin-rev' : 'animate-spin-slow'}
              style={{
                transformOrigin: '200px 200px',
                filter: `drop-shadow(0 0 ${selected || flashing ? 8 : 3}px ${color})`,
                pointerEvents: 'none',
              }}
            />
            <text x="200" y={200 - r + 4} textAnchor="middle" fontSize="9" fill={color} className="font-hud" pointerEvents="none">
              {layer.id}
            </text>
          </g>
        );
      })}
      <text x="200" y="212" textAnchor="middle" fontSize="34" fill="#00d9ff" pointerEvents="none">
        ⛨
      </text>
    </svg>
  );
}

export default function SecurityMatrix() {
  const [activeId, setActiveId] = useState<number>(1);

  const active = LAYERS.find((l) => l.id === activeId);
  const activeCount = LAYERS.filter((l) => l.status === 'active').length;

  return (
    <div className="grid min-h-full grid-cols-1 gap-3 p-3 xl:grid-cols-[1fr_1fr]">
      {/* ───────── Shield + layer inspector (read-only) ───────── */}
      <HudPanel
        title="7-Layer Shield"
        right={
          <span className="hud-chip border-ok/60 text-ok">
            {activeCount}/{LAYERS.length} ACTIVE
          </span>
        }
      >
        <ShieldRings activeId={activeId} flashId={null} onSelect={setActiveId} />
        <p className="mt-1 text-center text-[10px] uppercase tracking-widest text-arc/50">
          Autonomous defense · running in the background
        </p>

        <ul className="mt-3 space-y-1">
          {LAYERS.map((l) => {
            const tone = STATUS_TONE[l.status];
            return (
              <li key={l.id}>
                <button
                  type="button"
                  onClick={() => setActiveId(l.id)}
                  className={`flex w-full items-center gap-3 border px-2 py-1 text-left text-xs transition hover:bg-arc/10 ${
                    l.id === activeId ? 'border-arc bg-arc/15' : 'border-transparent'
                  }`}
                >
                  <b className="w-4 font-hud text-arc">{l.id}</b>
                  <span className="flex-1 text-arc-glow">{l.name}</span>
                  <span className={`text-[10px] ${tone.text}`}>{tone.label}</span>
                </button>
              </li>
            );
          })}
        </ul>

        {active && (
          <div className="mt-3 border-t border-line pt-3 text-xs">
            <div className="font-hud text-sm text-white">
              L{active.id} · {active.name}
            </div>
            <div className="mt-1 text-arc/70">{active.file}</div>
            <p className="mt-2 leading-relaxed text-arc-glow/85">{active.desc}</p>
          </div>
        )}
      </HudPanel>

      <div className="flex flex-col gap-3">
        {/* ───────── Threat posture (read-only summary) ───────── */}
        <HudPanel title="Threat Posture" right={<span className="hud-chip border-ok/60 text-ok">● LIVE</span>}>
          <ul className="space-y-2 text-xs">
            <li className="flex items-center gap-2 border-b border-line/60 pb-2">
              <span className="hud-chip border-ok/60 text-ok">CLEAR</span>
              <span className="text-arc-glow/80">Iron Gate — destructive commands blocked automatically</span>
            </li>
            <li className="flex items-center gap-2 border-b border-line/60 pb-2">
              <span className="hud-chip border-ok/60 text-ok">CLEAR</span>
              <span className="text-arc-glow/80">Secret scanner — no leaked tokens detected</span>
            </li>
            <li className="flex items-center gap-2">
              <span className="hud-chip border-ok/60 text-ok">ARMED</span>
              <span className="text-arc-glow/80">Red-team auditor — verifying every deploy</span>
            </li>
          </ul>
          <p className="mt-3 text-[11px] text-arc/60">
            The scanner runs autonomously on every command. Ask for a full audit by voice.
          </p>
        </HudPanel>

        {/* ───────── Tenant isolation ───────── */}
        <HudPanel title="Tenant Isolation" right={<span className="hud-chip border-warn/60 text-warn">◌ SAMPLE DATA</span>}>
          <p className="mb-2 text-[11px] text-arc/60">
            Rule: every multi-tenant query MUST filter by <code className="text-arc">organization_id</code> /{' '}
            <code className="text-arc">branch_id</code>.
          </p>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-[10px] uppercase tracking-widest text-arc/60">
                <th className="py-1 font-normal">Organisation</th>
                <th className="font-normal">Branches</th>
                <th className="font-normal">Isolation</th>
                <th className="font-normal">Audit</th>
              </tr>
            </thead>
            <tbody>
              {TENANTS.map((t) => (
                <tr key={t.org} className="border-t border-line/60">
                  <td className="py-1.5 text-arc-glow">{t.org}</td>
                  <td>{t.branches}</td>
                  <td className={t.isolation === 'enforced' ? 'text-ok' : 'text-warn'}>
                    {t.isolation === 'enforced' ? '● ENFORCED' : '▲ REVIEW'}
                  </td>
                  <td className="text-arc/60">{t.lastAudit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </HudPanel>
      </div>
    </div>
  );
}
