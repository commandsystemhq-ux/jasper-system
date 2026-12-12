/**
 * CommandCenter.jsx — Home screen: Arc Reactor + 8 orbital modules + status rail.
 *
 * The status numbers are placeholders until the FastAPI bridge exists (Priority B).
 * They are isolated in the `STATS` constant so wiring a real API later is a
 * one-line change.
 */
import OrbitalModules from '../components/OrbitalModules.jsx';
import HudPanel from '../components/HudPanel.jsx';
import { MODULES } from '../lib/modules.js';

const STATS = [
  { k: 'Core', v: 'ONLINE', tone: 'text-ok' },
  { k: 'Modules ready', v: `${MODULES.filter((m) => m.ready).length} / ${MODULES.length}`, tone: 'text-arc' },
  { k: 'Security layers', v: '7 / 7', tone: 'text-ok' },
  { k: 'Swarm agents', v: 'STANDBY', tone: 'text-warn' },
];

export default function CommandCenter() {
  return (
    <div className="grid min-h-full grid-cols-1 gap-4 p-4 lg:grid-cols-[260px_1fr_260px]">
      <aside className="order-2 flex flex-col gap-4 lg:order-1">
        <HudPanel title="System Status">
          <ul className="space-y-2 text-xs">
            {STATS.map((s) => (
              <li key={s.k} className="flex justify-between border-b border-line/60 pb-1">
                <span className="text-arc/70">{s.k}</span>
                <b className={s.tone}>{s.v}</b>
              </li>
            ))}
          </ul>
        </HudPanel>
        <HudPanel title="Directive">
          <p className="text-xs leading-relaxed text-arc-glow/80">
            “Sometimes you gotta run before you can walk.” — T. Stark
          </p>
        </HudPanel>
      </aside>

      <section className="order-1 flex flex-col items-center justify-center py-2 lg:order-2">
        <h1 className="mb-1 animate-flicker text-center font-hud text-2xl font-extrabold tracking-[0.4em] text-arc text-glow sm:text-3xl">
          COMMAND CENTER
        </h1>
        <p className="mb-4 text-[11px] uppercase tracking-[0.3em] text-arc/60">Stark Industries · Jasper OS</p>
        <OrbitalModules />
      </section>

      <aside className="order-3 flex flex-col gap-4">
        <HudPanel title="Quick Access">
          <ul className="space-y-1 text-xs">
            {MODULES.filter((m) => m.ready).map((m) => (
              <li key={m.id}>
                <a className="block border border-transparent px-2 py-1 hover:border-arc/40 hover:bg-arc/10" href={`#${m.path}`}>
                  {m.icon} {m.label}
                </a>
              </li>
            ))}
          </ul>
        </HudPanel>
        <HudPanel title="Roadmap">
          <p className="text-xs text-arc-glow/70">
            Priority A: foundation ✔<br />
            Priority B: live API bridge, remaining 5 modules.
          </p>
        </HudPanel>
      </aside>
    </div>
  );
}
