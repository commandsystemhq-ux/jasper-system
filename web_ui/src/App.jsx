import { lazy, Suspense, useEffect, useState } from 'react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import ScanlineOverlay from './components/ScanlineOverlay.jsx';
import CommandCenter from './pages/CommandCenter.jsx';
import { TrainingLab, SwarmControl, EngineeringLab, NightShift, VoiceEngine, SkillForge, Analytics, SystemLogs, IPhoneBridge, SettingsConfig, AboutPage } from './pages/AllNewPages.jsx';
import { ErrorBoundary, LoadingSpinner, ToastContainer, MomentOverlay, RoutineModal, CommandPalette, GestureOverlay, JarvisWakeSequence } from './components/CinematicOverlays.jsx';
import { useJasperStore } from './stores/useJasperStore.js';
import { useVoiceLoop } from './hooks/useVoice.js';
import { useHandGestures, AirCursor } from './hooks/useGestures.jsx';

const HologramWorkshop = lazy(() => import('./pages/HologramWorkshop.jsx'));
const MemoryVault = lazy(() => import('./pages/MemoryVault.jsx'));
const SecurityMatrix = lazy(() => import('./pages/SecurityMatrix.jsx'));

function AppShell() {
  const { connectWs, setPaletteOpen, setAwake, addToast, gestureEnabled, lang } = useJasperStore();
  const navigate = useNavigate();
  const [showWake, setShowWake] = useState(true);

  useVoiceLoop();
  const { landmarks, gestureLabel, cursorPos, isPinned, clickRipple, trail } = useHandGestures((g) => {
    if (g.type === 'swipe_right') navigate('/workshop');
    else if (g.type === 'swipe_left') navigate('/');
    else if (g.type === 'fist') { setAwake(false); addToast('warning', 'Emergency Sleep (Fist)'); }
  });

  useEffect(() => {
    connectWs();
    const onKey = (e) => {
      // Ctrl+K → Command Palette
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen(true); }
      // Ctrl+Shift+J → Wake Word (JARVIS activated)
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'j') {
        e.preventDefault();
        setShowWake(true);
        setAwake(true);
        addToast('success', lang === 'ar' ? 'JARVIS مفعّل — في الخدمة يا سيدي' : 'JARVIS activated — At your service, Sir');
      }
    };
    window.addEventListener('keydown', onKey);
    // Auto-dismiss wake sequence after 4s or on click
    const t = setTimeout(() => setShowWake(false), 4500);
    return () => { window.removeEventListener('keydown', onKey); clearTimeout(t); };
  }, []);

  return (
    <>
      <ScanlineOverlay />
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<CommandCenter />} />
          <Route path="/workshop" element={<Suspense fallback={<LoadingSpinner />}><HologramWorkshop /></Suspense>} />
          <Route path="/memory" element={<Suspense fallback={<LoadingSpinner />}><MemoryVault /></Suspense>} />
          <Route path="/security" element={<Suspense fallback={<LoadingSpinner />}><SecurityMatrix /></Suspense>} />
          <Route path="/training" element={<TrainingLab />} />
          <Route path="/swarm" element={<SwarmControl />} />
          <Route path="/engineering" element={<EngineeringLab />} />
          <Route path="/night-shift" element={<NightShift />} />
          <Route path="/voice" element={<VoiceEngine />} />
          <Route path="/skills" element={<SkillForge />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/logs" element={<SystemLogs />} />
          <Route path="/iphone" element={<IPhoneBridge />} />
          <Route path="/settings" element={<SettingsConfig />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      <CommandPalette />
      <RoutineModal />
      <ToastContainer />
      <MomentOverlay />
      <GestureOverlay landmarks={landmarks} label={gestureLabel} />
      {gestureEnabled && <AirCursor cursorPos={cursorPos} isPinned={isPinned} clickRipple={clickRipple} trail={trail} />}
      <JarvisWakeSequence show={showWake} onDone={() => setShowWake(false)} />
    </>
  );
}
export default function App() { return (<ErrorBoundary><AppShell /></ErrorBoundary>); }
