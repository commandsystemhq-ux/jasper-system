import { lazy, Suspense, useEffect, useState } from 'react';
import { Route, Routes } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import Layout from './components/Layout.jsx';
import ScanlineOverlay from './components/ScanlineOverlay.jsx';
import ArcReactor from './components/ArcReactor.jsx';
import CommandCenter from './pages/CommandCenter.jsx';
import { TrainingLab, SwarmControl, EngineeringLab, NightShift, VoiceEngine, SkillForge, Analytics, SystemLogs, IPhoneBridge, SettingsConfig, AboutPage } from './pages/AllNewPages.jsx';
import { ErrorBoundary, LoadingSpinner, ToastContainer, MomentOverlay, RoutineModal, CommandPalette, JarvisWakeSequence } from './components/CinematicOverlays.jsx';
import { useJasperStore, HOLOGRAMS } from './stores/useJasperStore.js';
import { useVoiceLoop } from './hooks/useVoice.js';
import { useHandGestures, useGazeAwareness } from './hooks/useGestures.jsx';
import { gestureBus } from './lib/gestureBus.js';

const HologramWorkshop = lazy(() => import('./pages/HologramWorkshop.jsx'));
const MemoryVault = lazy(() => import('./pages/MemoryVault.jsx'));
const SecurityMatrix = lazy(() => import('./pages/SecurityMatrix.jsx'));

function AppShell() {
  const { connectWs, setPaletteOpen, addToast, gestureEnabled, lang, activeOverlay, closeHologram, fetchVoiceStatus, voiceState, inhale } = useJasperStore();
  const [showWake, setShowWake] = useState(false);

  useVoiceLoop();
  // Gestures run in the background (100% hidden camera) — no visual output.
  // Vision ON/OFF is gesture-driven (Fist→Open ×1 / ×2) inside the hook.
  useHandGestures((g) => {
    gestureBus.emit(g); // forward to pages that need it (HologramWorkshop…)
    if (g.type === 'fist_hold') {
      useJasperStore.getState().triggerSleep();
      addToast('warning', lang === 'ar' ? 'نوم طارئ (قبضة مطوّلة)' : 'Emergency Sleep (Fist hold)');
    }
    // ── Palm sweep → dismiss any hologram / terminal / schematic → pure reactor ──
    if (g.type === 'swipe_l' || g.type === 'swipe_r') {
      const st = useJasperStore.getState();
      if (st.activeOverlay || st.terminalVisible || st.diagramSubject) {
        st.closeHologram();
        st.closeTerminal();
        st.hideDiagram();
        addToast('info', lang === 'ar' ? 'عودة إلى المفاعل النقي' : 'Back to the pure reactor');
      }
    }
  });
  // Gaze awareness: face facing the camera → instant response / gaze wake.
  useGazeAwareness();

  useEffect(() => {
    connectWs();
    fetchVoiceStatus(); // Voice Lock: is Youssef's REAL voiceprint enrolled?
  }, []);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen(true); }
      if (ctrlShiftJ(e)) {
        e.preventDefault();
        useJasperStore.getState().triggerWake('manual');
        addToast('success', lang === 'ar' ? 'J.A.S.P.E.R. مفعّل — في الخدمة يا سيدي' : 'J.A.S.P.E.R. activated — At your service, Sir');
      }
      // Esc closes the hologram window
      if (e.key === 'Escape' && activeOverlay) closeHologram();
    };
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('keydown', onKey); };
  }, [activeOverlay]);

  // Overlay renderer — pages open as hologram windows (read-only, voice-triggered)
  const OVERLAY_MAP = {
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

  const OverlayComponent = activeOverlay ? OVERLAY_MAP[activeOverlay] : null;
  const holoMeta = activeOverlay ? HOLOGRAMS[activeOverlay] : null;

  return (
    <>
      <ScanlineOverlay />
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<CommandCenter />} />
        </Route>
      </Routes>

      {/* ── Hologram window — opens by voice, closes by voice / ✕ / Esc ──
           (the 3D workshop is EXEMPT: it renders as a full spatial dimension) */}
      {OverlayComponent && activeOverlay !== 'workshop' && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5"
          onClick={closeHologram}
        >
          <div
            className="hologram-window w-full max-w-5xl max-h-[88vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-label={holoMeta?.label[lang] || 'Hologram'}
          >
            {/* Hologram header */}
            <div className="flex items-center gap-3 px-4 py-3 border-b border-[var(--jasper-accent)]/40 bg-black/60 shrink-0">
              <span className="text-2xl accent-text" style={{ textShadow: '0 0 12px var(--jasper-glow)' }}>
                {holoMeta?.icon || '◈'}
              </span>
              <div className="min-w-0">
                <h2 className="font-bold accent-text tracking-wide text-sm truncate" style={{ fontFamily: 'Orbitron, Cairo, sans-serif' }}>
                  {holoMeta?.label[lang] || (lang === 'ar' ? 'هولوغرام' : 'Hologram')}
                </h2>
                <span className="text-[9px] text-zinc-500 uppercase tracking-[0.25em]">
                  {lang === 'ar' ? 'هولوغرام · عرض فقط' : 'Hologram · Read-only'}
                </span>
              </div>
              <span className="flex-1" />
              <span className="hidden sm:flex items-center gap-1.5 text-[10px] px-2 py-0.5 rounded-full border border-emerald-500/50 text-emerald-300 bg-emerald-500/10">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                {lang === 'ar' ? 'بث حي' : 'LIVE'}
              </span>
              <button
                onClick={closeHologram}
                title={lang === 'ar' ? 'إغلاق (أو قل "اقفل")' : 'Close (or say "close")'}
                className="p-1.5 rounded-md border border-zinc-700 text-zinc-400 hover:border-[var(--jasper-accent)] hover:accent-text transition"
              >
                ✕
              </button>
            </div>

            {/* Hologram content (read-only display) */}
            <div className="overflow-y-auto min-h-0 flex-1 hologram-scan">
              <Suspense fallback={<LoadingSpinner />}>
                <OverlayComponent />
              </Suspense>
            </div>
          </div>
        </div>
      )}

      {/* ════════════════════════════════════════════════════════════════════
          SPATIAL 3D WORKSHOP — a full 100vw × 100vh dimension that BURSTS OUT
          of the Arc Reactor core (scale 0 → 1 from dead center, blur 18 → 0),
          and on "خلاص كلوز" the Singularity Inhale sucks it back into the
          core (scale → 0, blur → 22px) while the companion orb glides home.
          ════════════════════════════════════════════════════════════════════ */}
      <AnimatePresence>
        {activeOverlay === 'workshop' && (
          <motion.div
            key="spatial-workshop"
            className="fixed inset-0 z-50"
            initial={{ scale: 0, opacity: 0, filter: 'blur(18px)' }}
            animate={{ scale: 1, opacity: 1, filter: 'blur(0px)' }}
            exit={{ scale: 0, opacity: 0, filter: 'blur(22px)' }}
            transition={{ duration: 0.52, ease: [0.16, 1, 0.3, 1] }}
            style={{ transformOrigin: 'center center' }}
            role="dialog"
            aria-modal="true"
            aria-label="Spatial Holographic Workshop"
          >
            <Suspense fallback={<LoadingSpinner />}>
              <HologramWorkshop />
            </Suspense>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ════════════════════════════════════════════════════════════════════
          FLOATING COMPANION ORB — the Arc Reactor's scaled-down self (~110px),
          fully alive (audio-synced pulse, voiceState ring, inhale).
          Enters: blooms at dead center (scale 2.2) → glides to the corner
          (right 28 / bottom 28, scale 1).
          Exits:  glides back to dead center and expands (scale 2.2) as the
          3D space is inhaled — then dissolves into the pure reactor.
          Clicking it = closeHologram().
          ════════════════════════════════════════════════════════════════════ */}
      <AnimatePresence>
        {activeOverlay === 'workshop' && (
          <motion.div
            key="companion-orb"
            className="fixed z-[60]"
            style={{ left: '50%', top: '50%' }}
            initial={{ x: 0, y: 0, xPercent: -50, yPercent: -50, scale: 2.2 }}
            animate={{
              x: (typeof window !== 'undefined' ? window.innerWidth : 1920) / 2 - 83,
              y: (typeof window !== 'undefined' ? window.innerHeight : 1080) / 2 - 83,
              xPercent: -50,
              yPercent: -50,
              scale: 1,
            }}
            exit={{ x: 0, y: 0, xPercent: -50, yPercent: -50, scale: 2.2 }}
            transition={{ duration: 0.52, ease: [0.16, 1, 0.3, 1] }}
          >
            <button
              type="button"
              onClick={() => closeHologram()}
              className="rounded-full focus:outline-none"
              title={lang === 'ar' ? 'المفاعل — انقر للإغلاق' : 'Arc Reactor — click to dismiss'}
              aria-label="Arc Reactor companion orb"
            >
              <ArcReactor
                size={110}
                talking={voiceState === 'speaking'}
                inhale={inhale}
                voiceState={voiceState}
              />
            </button>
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

function ctrlShiftJ(e) {
  return e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'j';
}

export default function App() { return (<ErrorBoundary><AppShell /></ErrorBoundary>); }
