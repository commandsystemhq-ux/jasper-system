import React, { useEffect } from 'react';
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
    <header className="fixed top-0 left-0 right-0 z-50 bg-black/80 backdrop-blur-xl border-b border-cyan-500/20">
      <div className="max-w-[1400px] mx-auto px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <div 
              className="w-2.5 h-2.5 rounded-full animate-pulse"
              style={{ backgroundColor: moodColors[mood], boxShadow: `0 0 8px ${moodColors[mood]}` }}
            />
            <span className="orbitron text-xs tracking-[0.2em] text-cyan-300">
              JASPER OS v3.0
            </span>
          </div>
          <div className="hidden md:flex items-center gap-2 text-[10px] text-gray-500">
            <span className="px-2 py-0.5 rounded border border-gray-700/50">
              {voiceState === 'idle' ? t('idle', lang) : t(voiceState as any, lang)}
            </span>
          </div>
        </div>
        
        <div className="flex items-center gap-3">
          <span className="text-[10px] text-gray-500 hidden lg:block max-w-[200px] truncate">
            {statusMsg}
          </span>
          <button
            onClick={toggleLang}
            className="orbitron text-[10px] px-2 py-1 border border-cyan-500/30 rounded text-cyan-400 hover:bg-cyan-500/10 transition-all cursor-pointer"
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
    <footer className="fixed bottom-0 left-0 right-0 z-50 bg-black/80 backdrop-blur-xl border-t border-cyan-500/20">
      <div className="max-w-[1400px] mx-auto px-4 py-2 flex items-center justify-between text-[10px]">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5 text-gray-400">
            <Cpu size={12} className="text-cyan-400" />
            <span>{stats.gpuUsage}%</span>
          </div>
          <div className="flex items-center gap-1.5 text-gray-400">
            <Thermometer size={12} className="text-orange-400" />
            <span>{stats.gpuTemp}°C</span>
          </div>
          <div className="flex items-center gap-1.5 text-gray-400">
            <MemoryStick size={12} className="text-purple-400" />
            <span>{vramPercent}% VRAM</span>
          </div>
          <div className="hidden md:flex items-center gap-1.5 text-gray-400">
            <Activity size={12} className="text-green-400" />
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
          className="fixed inset-0 z-[100] flex items-start justify-center pt-[20vh] bg-black/60 backdrop-blur-sm"
          onClick={() => setPalette(false)}
        >
          <motion.div
            initial={{ scale: 0.95, y: -10 }}
            animate={{ scale: 1, y: 0 }}
            exit={{ scale: 0.95, y: -10 }}
            className="w-full max-w-lg bg-[#0a0a0a] border border-cyan-500/30 rounded-lg shadow-[0_0_30px_rgba(0,217,255,0.2)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 border-b border-cyan-500/20">
              <input
                autoFocus
                className="w-full bg-transparent border-none outline-none text-sm text-white placeholder-gray-500"
                placeholder="Type a command..."
              />
            </div>
            <div className="p-3 text-[10px] text-gray-600">
              Press Escape to close
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export const Layout: React.FC = () => {
  const location = useLocation();
  
  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white" dir="rtl">
      <TopBar />
      <main className="pt-16 pb-12 min-h-screen">
        <AnimatePresence mode="wait">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.2 }}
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
