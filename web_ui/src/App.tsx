import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence, useMotionValue, animate } from 'framer-motion';
import Layout from './components/jasper/Layout';
import ScanlineOverlay from './components/jasper/ScanlineOverlay';
import ArcReactor from './components/jasper/ArcReactor';
import { SpatialHud } from './components/jasper/SpatialHud';
import CommandCenter from './pages/CommandCenter';
import { TrainingLab, SwarmControl, EngineeringLab, NightShift, VoiceEngine, SkillForge, Analytics, SystemLogs, IPhoneBridge, SettingsConfig, AboutPage } from './pages/AllNewPages';
import { ErrorBoundary, LoadingScreen, ToastContainer, MomentOverlay, RoutineModal, CommandPalette, JarvisWakeSequence } from './components/ui';
import { useJasperStore, HOLOGRAMS } from './stores/useJasperStore';
import { useVoiceLoop, stopSpeaking, playHudTone } from './hooks/useVoice';
import { useHandGestures, useGazeAwareness } from './hooks/useGestures';
import { gestureBus } from './lib/gestureBus';

const HologramWorkshop = lazy(() => import('./pages/HologramWorkshop'));
const MemoryVault = lazy(() => import('./pages/MemoryVault'));
const SecurityMatrix = lazy(() => import('./pages/SecurityMatrix'));

type OverlayKey = 'workshop' | 'memory' | 'security' | 'training' | 'swarm' | 'engineering' | 'night-shift' | 'voice' | 'skills' | 'analytics' | 'logs' | 'iphone' | 'settings' | 'about';

// The real /<key> routes (Phase A §1.9). Kept in sync with `activeOverlay`
// so the Command Palette, voice ("open the workshop") and the URL all agree.
const ROUTE_KEYS: OverlayKey[] = ['workshop', 'memory', 'security', 'training', 'swarm', 'engineering', 'night-shift', 'voice', 'skills', 'analytics', 'logs', 'iphone', 'settings', 'about'];

const OVERLAY_MAP: Record<OverlayKey, React.ComponentType> = {
  workshop: HologramWorkshop,
  memory: MemoryVault,
  security: SecurityMatrix,
  training: TrainingLab,
  swarm: SwarmControl,
  engineering: EngineeringLab,
  'night-shift': NightShift,
  voice: VoiceEngine,
  skills: SkillForge,
  analytics: Analytics,
  logs: SystemLogs,
  iphone: IPhoneBridge,
  settings: SettingsConfig,
  about: AboutPage,
};

function AppShell() {
  const { connectWs, setPaletteOpen, addToast, lang, activeOverlay, closeHologram, fetchVoiceStatus, voiceState, inhale, heardText, liveLine } = useJasperStore();
  const [showWake, setShowWake] = useState(false);

  const orbX = useMotionValue(0);
  const orbY = useMotionValue(0);
  const dragMovedRef = useRef(false);
  const [bounds, setBounds] = useState({ left: -500, right: 500, top: -320, bottom: 320 });

  useEffect(() => {
    const updateBounds = () => {
      if (typeof window === 'undefined') return;
      const hw = Math.max(95, window.innerWidth / 2 - 105);
      const hh = Math.max(110, window.innerHeight / 2 - 125);
      setBounds({ left: -hw, right: hw, top: -hh, bottom: hh });
    };
    updateBounds();
    window.addEventListener('resize', updateBounds);
    return () => window.removeEventListener('resize', updateBounds);
  }, []);

  const hasOverlay = Boolean(activeOverlay);

  // ── Two-way sync: real /<key> routes ⇄ activeOverlay (Phase A §1.9) ──────
  // Rendering is URL-driven (so direct nav + reload work). The store's
  // `activeOverlay` is a synced mirror so the Command Palette, voice
  // ("open the workshop") and the back button all agree. A ref records the
  // last reconciled (overlay, path) pair so we always know WHICH side changed
  // and never loop.
  const navigate = useNavigate();
  const location = useLocation();
  const lastSynced = useRef<{ overlay: string | null; path: string }>({ overlay: null, path: '/' });
  useEffect(() => {
    const last = lastSynced.current;
    const path = location.pathname;
    const overlay = activeOverlay;
    const pathForOverlay = (k: string | null) => (k ? `/${k}` : '/');
    const overlayForPath = (p: string) => {
      const seg = p.replace(/^\//, '');
      return seg && ROUTE_KEYS.includes(seg as OverlayKey) ? seg : null;
    };

    if (path !== last.path) {
      // URL is the source of change (direct nav / back button / Playwright) → mirror into the store.
      const next = overlayForPath(path);
      lastSynced.current = { overlay: next, path };
      if (next !== overlay) {
        if (next) useJasperStore.getState().setActiveOverlay(next);
        else useJasperStore.getState().closeHologram();
      }
    } else if (overlay !== last.overlay) {
      // Store is the source of change (palette / voice / keyboard) → mirror into the URL.
      const target = pathForOverlay(overlay);
      lastSynced.current = { overlay, path: target };
      if (path !== target) navigate(target);
    }
  }, [activeOverlay, location.pathname, navigate]);

  useEffect(() => {
    if (hasOverlay) {
      orbX.set(0);
      orbY.set(0);
      const targetX = typeof window !== 'undefined' ? Math.max(95, window.innerWidth / 2 - 115) : 400;
      const targetY = typeof window !== 'undefined' ? Math.max(110, window.innerHeight / 2 - 135) : 260;
      const cx = animate(orbX, targetX, { duration: 0.55, ease: [0.16, 1, 0.3, 1] });
      const cy = animate(orbY, targetY, { duration: 0.55, ease: [0.16, 1, 0.3, 1] });
      return () => { cx.stop(); cy.stop(); };
    }
    return undefined;
  }, [hasOverlay, orbX, orbY]);

  useVoiceLoop();

  useHandGestures((g: { type: string }) => {
    gestureBus.emit(g);
    if (g.type === 'fist_hold') {
      useJasperStore.getState().triggerSleep();
      addToast('warning', lang === 'ar' ? 'نوم طارئ (قبضة مطوّلة)' : 'Emergency Sleep (Fist hold)');
    }
    if (g.type === 'swipe_l' || g.type === 'swipe_r') {
      const st = useJasperStore.getState();
      if (st.activeOverlay || st.terminalVisible || st.diagramSubject) {
        st.closeHologram();
        st.closeTerminal();
        st.hideDiagram();
        addToast('info', 'Back to the pure reactor');
      }
    }
  });
  useGazeAwareness();

  useEffect(() => {
    connectWs();
    fetchVoiceStatus();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen(true); }
      if (ctrlShiftJ(e)) {
        e.preventDefault();
        useJasperStore.getState().triggerWake('manual');
        addToast('success', 'J.A.S.P.E.R. activated — At your service, Sir');
      }
      if (e.key === 'Escape' && activeOverlay) closeHologram();
    };
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('keydown', onKey); };
  }, [activeOverlay]);

  const activeKey = (location.pathname.replace(/^\//, '') || null) as OverlayKey | null;
  const OverlayComponent = activeKey && OVERLAY_MAP[activeKey] ? OVERLAY_MAP[activeKey] : null;
  const holoMeta = activeKey ? HOLOGRAMS[activeKey] : null;

  // A route that renders nothing — the overlay is rendered separately (URL-driven).
  const NullOverlay = () => null;

  return (
    <>
      <ScanlineOverlay />
      <div className={OverlayComponent ? 'opacity-0 pointer-events-none transition-opacity duration-300' : 'opacity-100 transition-opacity duration-300'}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<CommandCenter />} />
            {ROUTE_KEYS.map((k) => (
              <Route key={k} path={k} element={<NullOverlay />} />
            ))}
          </Route>
        </Routes>
      </div>

      <AnimatePresence>
        {OverlayComponent && (
          <motion.div
            key={`spatial-${activeOverlay}`}
            className="fixed inset-0 z-50 bg-[#020509]"
            initial={{ scale: 0.02, opacity: 0, clipPath: 'circle(0% at 50% 50%)', filter: 'blur(20px)' }}
            animate={{ scale: 1, opacity: 1, clipPath: 'circle(150% at 50% 50%)', filter: 'blur(0px)' }}
            exit={{ scale: 0.02, opacity: 0, clipPath: 'circle(0% at 50% 50%)', filter: 'blur(24px)' }}
            transition={{ duration: 0.52, ease: [0.16, 1, 0.3, 1] }}
            style={{ transformOrigin: 'center center' }}
            role="dialog"
            aria-modal="true"
            aria-label={holoMeta?.label?.en || 'Spatial Workspace'}
          >
            {activeOverlay === 'workshop' ? (
              <Suspense fallback={<LoadingScreen />}>
                <HologramWorkshop />
              </Suspense>
            ) : (
              <div className="w-screen h-screen flex flex-col bg-[#020509] text-zinc-100 overflow-hidden">
                <div className="flex items-center gap-3 px-5 py-3 border-b border-[var(--jasper-accent)]/30 bg-black/70 backdrop-blur-md shrink-0">
                  <span className="text-xl accent-text" style={{ textShadow: '0 0 12px var(--jasper-glow)' }}>
                    {holoMeta?.icon || '◈'}
                  </span>
                  <div className="min-w-0">
                    <h2 className="font-bold accent-text tracking-widest text-sm uppercase truncate" style={{ fontFamily: 'Orbitron, sans-serif' }}>
                      {holoMeta?.label?.en || activeOverlay}
                    </h2>
                    <span className="text-[9px] text-zinc-500 uppercase tracking-[0.25em]">
                      Spatial Dimension · Voice Controlled
                    </span>
                  </div>
                  <span className="flex-1" />
                  <span className="hidden sm:flex items-center gap-1.5 text-[10px] px-2.5 py-0.5 rounded-full border border-emerald-500/50 text-emerald-300 bg-emerald-500/10">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    LIVE
                  </span>
                  <button
                    type="button"
                    onClick={closeHologram}
                    title='Close (or say "Close")'
                    className="px-3 py-1 rounded-full border border-white/15 bg-white/5 text-xs text-zinc-300 hover:border-[var(--jasper-accent)] hover:text-white transition"
                  >
                    Close ✕
                  </button>
                </div>
                <div className="overflow-y-auto min-h-0 flex-1 p-4 sm:p-6">
                  <Suspense fallback={<LoadingScreen />}>
                    <OverlayComponent />
                  </Suspense>
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {OverlayComponent && (
          <motion.div
            key="companion-orb"
            className="fixed z-[60] cursor-grab active:cursor-grabbing select-none"
            style={{
              left: '50%',
              top: '50%',
              x: orbX,
              y: orbY,
              translateX: '-50%',
              translateY: '-50%',
              touchAction: 'none',
            }}
            initial={{ scale: 2.0, opacity: 0.9 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ x: 0, y: 0, scale: 2.0, opacity: 0.15 }}
            transition={{ duration: 0.52, ease: [0.16, 1, 0.3, 1] }}
            drag
            dragMomentum={false}
            dragElastic={0.1}
            dragConstraints={bounds}
            onDragStart={() => { dragMovedRef.current = true; }}
            onDragEnd={() => { setTimeout(() => { dragMovedRef.current = false; }, 120); }}
          >
            <div className="flex flex-col items-center gap-1.5">
              <div
                role="button"
                tabIndex={0}
                onClick={() => {
                  if (dragMovedRef.current) { dragMovedRef.current = false; return; }
                  if (voiceState === 'speaking') stopSpeaking();
                  else { try { playHudTone('wake'); } catch {} }
                }}
                onDoubleClick={() => closeHologram()}
                className="rounded-full focus:outline-none"
                title="Drag anywhere · Tap to mute/ping · Double-click or say 'Close' to collapse"
                aria-label="Arc Reactor companion orb"
              >
                <SpatialHud size={172} compact>
                  <ArcReactor
                    size={114}
                    talking={voiceState === 'speaking'}
                    inhale={inhale}
                    voiceState={voiceState}
                  />
                </SpatialHud>
              </div>
              {(heardText || liveLine || voiceState !== 'idle') && (
                <div
                  translate="no"
                  className="notranslate pointer-events-none max-w-[230px] px-2.5 py-1.5 rounded-xl border border-[var(--jasper-accent)]/35 bg-black/80 backdrop-blur-md text-center shadow-lg"
                >
                  <div className="flex items-center justify-center gap-1.5 text-[9px] tracking-[0.2em] uppercase text-zinc-400">
                    <span
                      className={`w-1.5 h-1.5 rounded-full ${
                        voiceState === 'speaking'
                          ? 'bg-amber-400 animate-pulse'
                          : voiceState === 'thinking'
                          ? 'bg-violet-400 animate-pulse'
                          : 'bg-[var(--jasper-accent)] animate-pulse'
                      }`}
                    />
                    <span>{voiceState || 'listening'}</span>
                  </div>
                  {heardText && (
                    <p className="text-[10px] text-emerald-300 font-mono truncate mt-0.5">
                      SIR: {heardText}
                    </p>
                  )}
                  {liveLine && (
                    <p className="text-[11px] text-zinc-100 leading-snug line-clamp-2 mt-0.5">
                      {liveLine}
                    </p>
                  )}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <CommandPalette />
      <RoutineModal />
      <ToastContainer />
      <MomentOverlay />
      <JarvisWakeSequence show={showWake} onDone={() => setShowWake(false)} />
    </>
  );
}

function ctrlShiftJ(e: KeyboardEvent) {
  return e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'j';
}

export default function App() { return (<ErrorBoundary><AppShell /></ErrorBoundary>); }
