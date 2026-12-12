/**
 * Layout.jsx — Persistent shell: top HUD bar + route outlet.
 *
 * Uses <NavLink> so the active route is highlighted automatically
 * (it sets aria-current="page" and an `isActive` flag).
 */
import { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { MODULES } from '../lib/modules.js';

/** Live UTC clock — a small piece of "alive" HUD. */
function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id); // ALWAYS clean up intervals.
  }, []);
  return <span className="tabular-nums">{now.toISOString().slice(11, 19)} UTC</span>;
}

export default function Layout() {
  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line bg-void/90 px-4 py-2">
        <NavLink to="/" end className="font-hud text-sm font-extrabold tracking-[0.35em] text-arc text-glow">
          J.A.S.P.E.R
        </NavLink>

        <nav className="flex flex-1 flex-wrap gap-1" aria-label="Modules">
          {MODULES.map((m) => (
            <NavLink
              key={m.id}
              to={m.path}
              title={m.label}
              className={({ isActive }) =>
                `hud-btn !px-2 !py-1 ${m.ready ? '' : 'opacity-50'}`.concat(isActive ? ' !bg-arc/25 !text-white' : '')
              }
            >
              {m.icon} {m.short}
            </NavLink>
          ))}
        </nav>

        <div className="hidden items-center gap-3 text-[11px] text-arc/80 sm:flex">
          <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-ok shadow-[0_0_8px_#22e58b]" />
          <span>SYSTEM ONLINE</span>
          <Clock />
        </div>
      </header>

      <main className="relative min-h-0 flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
