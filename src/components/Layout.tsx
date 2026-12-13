import React, { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';
import { Cpu, Thermometer, MemoryStick, Clock, Activity } from 'lucide-react';

const TopBar: React.FC = () => {
  const { lang, mood, voiceState, statusMsg, toggleLang } = useJasperStore();
  
  const moodColors: Record<string, string> = {
    calm: '#00d9ff',
    focused: '#00ff88',
    playful: '#ffaa00',
    alert: '#ff3366',
  };
  
  return (
    <header className="fixed top-0 left-0 right-0 z-50 bg-black/85 backdrop-blur-xl" style={{ borderBottom: '1px solid rgba(0,217,255,0.15)' }}>
      <div className="max-w-[1400px] mx-auto px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <div 
              className="w-2 h-2 rounded-full animate-pulse"
              style={{ backgroundColor: moodColors[mood], boxShadow: `0 0 6px ${moodColors[mood]}` }}
            />
            <span className="orbitron text-[11px] tracking-[0.25em] text-cyan-300">
              JASPER OS v3.0
            </span>
          </div>
          <div className="hidden md:flex items-center gap-2 text-[10px] text-gray-500 mono">
            <span className="px-2 py-0.5 chamfer-xs" style={{ border: '1px solid rgba(0,217,255,0.15)' }}>
              {voiceState === 'idle' ? t('idle', lang) : t(voiceState as any, lang)}
            </span>
          </div>
        </div>
        
        <div className="flex items-center gap-3">
          <span className="text-[10px] text-gray-500 hidden lg:block max-w-[200px] truncate mono">
            {statusMsg}
          </span>
          <button
            onClick={toggleLang}
            className="orbitron text-[10px] px-2.5 py-1 chamfer-xs text-cyan-400 hover:bg-cyan-500/10 transition-all cursor-pointer"
            style={{ border: '1px solid rgba(0,217,255,0.25)' }}
          >
            {lang === 'ar' ? 'EN' : 'عربي'}
          </button>
        </div>
      </div>
    </header>
  );
};

const BottomBar: React.FC = () => {
  const { stats, lang } = useJasperStore();
  
  const vramPercent = Math.round((stats.vramUsed / stats.vramTotal) * 100);
  
  return (
    <footer className="fixed bottom-0 left-0 right-0 z-50 bg-black/85 backdrop-blur-xl" style={{ borderTop: '1px solid rgba(0,217,255,0.15)' }}>
      <div className="max-w-[1400px] mx-auto px-4 py-2 flex items-center justify-between text-[10px] mono">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5 text-gray-400">
            <Cpu size={11} className="text-cyan-400" />
            <span>{stats.gpuUsage}%</span>
          </div>
          <div className="flex items-center gap-1.5 text-gray-400">
            <Thermometer size={11} className="text-orange-400" />
            <span>{stats.gpuTemp}°C</span>
          </div>
          <div className="flex items-center gap-1.5 text-gray-400">
            <MemoryStick size={11} className="text-purple-400" />
            <span>{vramPercent}% VRAM</span>
          </div>
          <div className="hidden md:flex items-center gap-1.5 text-gray-400">
            <Activity size={11} className="text-green-400" />
            <span>{t('cpu', lang)}: {stats.cpuLoad}%</span>
          </div>
        </div>
        <div className="flex items-center gap-2 text-gray-600">
          <Clock size={10} />
          <span>L40S • 48GB</span>
        </div>
      </div>
    </footer>
  );
};

const CommandPalette: React.FC = () => {
  const { paletteOpen, setPalette } = useJasperStore();
  
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        setPalette(!paletteOpen);
      }
      if (e.key === 'Escape') setPalette(false);
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [paletteOpen, setPalette]);
  
  return (
    <AnimatePresence>
      {paletteOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[100] flex items-start justify-center pt-[20vh] bg-black/70 backdrop-blur-sm"
          onClick={() => setPalette(false)}
        >
          <motion.div
            initial={{ scale: 0.95, y: -10 }}
            animate={{ scale: 1, y: 0 }}
            exit={{ scale: 0.95, y: -10 }}
            className="w-full max-w-lg chamfer holo-panel"
            style={{ backgroundColor: 'rgba(10, 10, 10, 0.95)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4" style={{ borderBottom: '1px solid rgba(0,217,255,0.15)' }}>
              <input
                autoFocus
                className="w-full bg-transparent border-none outline-none text-sm text-white placeholder-gray-500"
                placeholder="Type a command..."
              />
            </div>
            <div className="p-3 text-[10px] text-gray-600 mono">
              Press Escape to close
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

/* ===== CINEMATIC BOOT SEQUENCE ===== */
const BootSequence: React.FC<{ onComplete: () => void }> = ({ onComplete }) => {
  const lines = [
    { text: 'JASPER OS v3.0 — INITIALIZING...', delay: 0 },
    { text: 'CORE SYSTEMS .............. ONLINE', delay: 600 },
    { text: 'NEURAL INTERFACE .......... ACTIVE', delay: 1200 },
    { text: 'VOICE MODULE .............. READY', delay: 1800 },
    { text: 'SECURITY LAYER ............ ARMED', delay: 2400 },
    { text: 'ALL SYSTEMS NOMINAL', delay: 3000 },
    { text: 'At your service, Sir.', delay: 3600 },
  ];
  
  useEffect(() => {
    const timer = setTimeout(onComplete, 4500);
    return () => clearTimeout(timer);
  }, [onComplete]);
  
  return (
    <motion.div
      className="fixed inset-0 z-[200] bg-black flex items-center justify-center"
      exit={{ opacity: 0, transition: { duration: 0.8 } }}
    >
      <div className="w-full max-w-md px-8">
        {lines.map((line, i) => (
          <motion.div
            key={i}
            className="boot-line mono text-xs md:text-sm text-cyan-400/80 mb-2"
            style={{ animationDelay: `${line.delay}ms` }}
          >
            <span className="text-cyan-600 mr-2">▸</span>
            {line.text}
          </motion.div>
        ))}
        {/* Progress bar */}
        <div className="mt-6 h-px bg-cyan-900/30">
          <motion.div
            className="h-px bg-cyan-400"
            initial={{ width: '0%' }}
            animate={{ width: '100%' }}
            transition={{ duration: 4, ease: 'linear' }}
            style={{ boxShadow: '0 0 8px rgba(0,217,255,0.6)' }}
          />
        </div>
      </div>
    </motion.div>
  );
};

export const Layout: React.FC = () => {
  const location = useLocation();
  const [booted, setBooted] = useState(false);
  void location;
  
  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white" dir="rtl">
      <AnimatePresence>
        {!booted && <BootSequence onComplete={() => setBooted(true)} />}
      </AnimatePresence>
      
      <TopBar />
      <main className="pt-16 pb-12 min-h-screen">
        <AnimatePresence mode="wait">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.25 }}
          >
            <Outlet />
          </motion.div>
        </AnimatePresence>
      </main>
      <BottomBar />
      <CommandPalette />
    </div>
  );
};
