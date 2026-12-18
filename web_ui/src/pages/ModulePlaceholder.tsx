/**
 * ModulePlaceholder.jsx — Shown for modules whose page is not built yet.
 * Reads the module from the registry by URL, so ONE component serves 5 routes.
 */
import { Link, useLocation } from 'react-router-dom';
import { MODULES } from '../data/modules';
import HudPanel from '../components/jasper/HudPanel';

export default function ModulePlaceholder() {
  const { pathname } = useLocation();
  const mod = MODULES.find((m) => m.path === pathname);

  return (
    <div className="flex h-full items-center justify-center p-6">
      <HudPanel title={mod ? mod.label : 'Unknown module'} className="max-w-md text-center">
        <div className="mb-3 text-5xl text-arc/60">{mod?.icon ?? '?'}</div>
        <p className="mb-4 text-xs text-arc-glow/80">{mod?.labelAr ?? 'No such module.'}</p>
        <p className="mb-4 text-xs text-warn">— Scheduled for Priority B —</p>
        <Link to="/" className="hud-btn inline-block">
          ← Command Center
        </Link>
      </HudPanel>
    </div>
  );
}
