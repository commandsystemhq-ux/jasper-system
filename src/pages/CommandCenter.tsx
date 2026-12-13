import React from 'react';
import { motion } from 'framer-motion';
import { ArcReactor } from '../components/jasper/ArcReactor';
import { ModuleButton } from '../components/jasper/ModuleButton';
import { Brain, Box, Mic, Shield, Database, Cpu, Settings, Activity } from 'lucide-react';

export const CommandCenter: React.FC = () => {
  const modules = [
    { id: 'command', icon: Brain, label: 'COMMAND', color: '#00d9ff' },
    { id: 'workshop', icon: Box, label: 'WORKSHOP', color: '#ff00aa' },
    { id: 'voice', icon: Mic, label: 'VOICE', color: '#00ff88' },
    { id: 'security', icon: Shield, label: 'SECURITY', color: '#ffaa00' },
    { id: 'memory', icon: Database, label: 'MEMORY', color: '#aa00ff' },
    { id: 'training', icon: Cpu, label: 'TRAINING', color: '#ff3366' },
    { id: 'analytics', icon: Activity, label: 'ANALYTICS', color: '#00ffee' },
    { id: 'config', icon: Settings, label: 'CONFIG', color: '#888888' },
  ];

  return (
    <div className="min-h-screen bg-black text-white font-mono relative overflow-hidden flex items-center justify-center">
      {/* الـ Arc Reactor في المنتصف */}
      <div className="absolute inset-0 flex items-center justify-center">
        <ArcReactor isAwake={true} size={260} />
      </div>

      {/* حلقة الـ 8 Modules المدارية */}
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
        {modules.map((mod, i) => {
          const angle = (i / modules.length) * Math.PI * 2 - Math.PI / 2;
          const x = Math.cos(angle) * 380; 
          const y = Math.sin(angle) * 380;
          return (
            <motion.div 
              key={mod.id} 
              className="absolute pointer-events-auto" 
              style={{ left: `calc(50% + ${x}px - 44px)`, top: `calc(50% + ${y}px - 44px)` }} 
              initial={{ opacity: 0, scale: 0 }} 
              animate={{ opacity: 1, scale: 1 }} 
              transition={{ delay: i * 0.08 }}
            >
              <ModuleButton icon={mod.icon} label={mod.label} color={mod.color} />
            </motion.div>
          );
        })}
      </div>

      {/* شريط الحالة العلوي */}
      <div className="absolute top-0 left-0 right-0 p-4 bg-black/70 backdrop-blur-md border-b border-cyan-500/30 z-10">
        <div className="flex justify-between items-center max-w-7xl mx-auto">
          <div className="flex items-center gap-3">
            <div className="w-3 h-3 bg-green-500 rounded-full animate-pulse shadow-[0_0_10px_#00ff88]" />
            <span className="orbitron text-cyan-400 text-sm tracking-widest">JASPER // STARK COMMAND OS v3.0</span>
          </div>
          <div className="orbitron text-cyan-400 text-sm">{new Date().toLocaleTimeString()}</div>
        </div>
      </div>

      {/* ترحيب سير */}
      <motion.div className="absolute bottom-12 left-0 right-0 text-center pointer-events-none" initial={{ opacity: 0, y: 25 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6 }}>
        <h1 className="text-2xl md:text-3xl orbitron text-cyan-400 mb-1 tracking-widest drop-shadow-[0_0_10px_rgba(0,217,255,0.5)]">WELCOME BACK, SIR</h1>
        <p className="text-gray-400 text-xs tracking-wider">All holographic systems & 44 tools fully operational</p>
      </motion.div>
    </div>
  );
};
