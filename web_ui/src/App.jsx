/**
 * App.jsx — Route table.
 *
 * PATTERN: lazy-loaded routes. Each heavy page becomes its own chunk, so
 * three.js is downloaded ONLY when the user opens the Workshop.
 * <Suspense> shows a HUD loader while the chunk streams in.
 *
 * Layout route: <Layout/> renders the top bar once and an <Outlet/> where the
 * matched child page appears — no page repeats the navigation markup.
 */
import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import ScanlineOverlay from './components/ScanlineOverlay.jsx';
import CommandCenter from './pages/CommandCenter.jsx';
import ModulePlaceholder from './pages/ModulePlaceholder.jsx';
import { MODULES } from './lib/modules.js';

const HologramWorkshop = lazy(() => import('./pages/HologramWorkshop.jsx'));
const MemoryVault = lazy(() => import('./pages/MemoryVault.jsx'));
const SecurityMatrix = lazy(() => import('./pages/SecurityMatrix.jsx'));

/** Map module id → real page element (only for `ready` modules). */
const PAGES = {
  workshop: <HologramWorkshop />,
  memory: <MemoryVault />,
  security: <SecurityMatrix />,
};

function Loader() {
  return (
    <div className="flex h-full items-center justify-center font-hud text-xs tracking-[0.4em] text-arc animate-pulse">
      INITIALIZING…
    </div>
  );
}

export default function App() {
  return (
    <>
      <ScanlineOverlay />
      <Suspense fallback={<Loader />}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<CommandCenter />} />
            {MODULES.map((m) => (
              <Route key={m.id} path={m.path} element={PAGES[m.id] ?? <ModulePlaceholder />} />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </Suspense>
    </>
  );
}
