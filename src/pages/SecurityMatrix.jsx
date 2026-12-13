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
import { useEffect, useRef, useState } from 'react';
import HudPanel from '../components/HudPanel.jsx';
import { LAYERS, TENANTS, scanText } from '../lib/securityModel.js';

const STATUS_TONE = {
  active: { text: 'text-ok', color: '#22e58b', label: 'ACTIVE' },
  standby: { text: 'text-warn', color: '#ffb020', label: 'STANDBY' },
  breach: { text: 'text-danger', color: '#ff3b4e', label: 'ALERT' },
};

const PRESETS = [
  { label: 'Safe command', text: 'pytest -q tests_unit/' },
  { label: 'Destructive', text: 'rm -rf /workspace/memory' },
  { label: 'Edit constitution', text: 'sed -i "s/MUST/MAY/" SECURITY.md' },
  { label: 'Leaked token', text: 'GITHUB = "ghp_' + 'a'.repeat(30) + '"' },
];

/** Concentric rings. Ring 1 (Constitution) is outermost. */
function ShieldRings({ activeId, flashId, onSelect }) {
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
  const [activeId, setActiveId] = useState(2);
  const [flashId, setFlashId] = useState(null);
  const [input, setInput] = useState(PRESETS[1].text);
  const [history, setHistory] = useState([]);
  const flashTimer = useRef(null);

  // Clear the pending timer on unmount (prevents setState on an unmounted component).
  useEffect(() => () => clearTimeout(flashTimer.current), []);

  const active = LAYERS.find((l) => l.id === activeId);
  const activeCount = LAYERS.filter((l) => l.status === 'active').length;

  function runScan() {
    if (!input.trim()) return;
    const result = scanText(input);
    setHistory((h) => [{ ...result, at: new Date().toLocaleTimeString(), text: input.slice(0, 60) }, ...h].slice(0, 6));
    const target = result.verdict === 'blocked' ? 2 : result.verdict === 'leak' ? 3 : null;
    if (target) {
      setFlashId(target);
      setActiveId(target);
      clearTimeout(flashTimer.current);
      flashTimer.current = setTimeout(() => setFlashId(null), 1800);
    }
  }

  const verdictUi = {
    clear: { text: 'CLEAR', cls: 'text-ok border-ok/60' },
    blocked: { text: 'IRON GATE BLOCKED', cls: 'text-danger border-danger/60' },
    leak: { text: 'SECRET LEAK', cls: 'text-warn border-warn/60' },
  };

  return (
    <div className="grid min-h-full grid-cols-1 gap-3 p-3 xl:grid-cols-[1fr_1fr]">
      {/* ───────── Shield + layer inspector ───────── */}
      <HudPanel
        title="7-Layer Shield"
        right={
          <span className="hud-chip border-ok/60 text-ok">
            {activeCount}/{LAYERS.length} ACTIVE
          </span>
        }
      >
        <ShieldRings activeId={activeId} flashId={flashId} onSelect={setActiveId} />
        <p className="mt-1 text-center text-[10px] uppercase tracking-widest text-arc/50">
          Layer status = static config · scanner below is live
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
        {/* ───────── Threat scanner ───────── */}
        <HudPanel title="Threat Scanner" right={<span className="hud-chip border-ok/60 text-ok">● LIVE LOGIC</span>}>
          <div className="mb-2 flex flex-wrap gap-1">
            {PRESETS.map((p) => (
              <button key={p.label} type="button" className="hud-btn !px-2 !py-1" onClick={() => setInput(p.text)}>
                {p.label}
              </button>
            ))}
          </div>
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            rows={3}
            spellCheck={false}
            aria-label="Command or code to scan"
            className="w-full resize-y border border-line bg-void p-2 text-xs text-arc-glow focus:border-arc focus:outline-none"
          />
          <button type="button" className="hud-btn mt-2 w-full" onClick={runScan}>
            ⌖ Scan
          </button>

          <ul className="mt-3 space-y-1 text-xs">
            {history.length === 0 && <li className="text-arc/50">No scans yet.</li>}
            {history.map((h, i) => (
              <li key={i} className="flex items-start gap-2 border-b border-line/60 pb-1">
                <span className="text-arc/50">{h.at}</span>
                <span className={`hud-chip shrink-0 ${verdictUi[h.verdict].cls}`}>{verdictUi[h.verdict].text}</span>
                <span className="min-w-0 flex-1 truncate text-arc-glow/80" title={h.text}>
                  {h.secrets.length ? h.secrets.join(', ') : h.text}
                </span>
              </li>
            ))}
          </ul>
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
