import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { ArcReactor } from '../components/jasper/ArcReactor';
import { ModuleButton } from '../components/jasper/ModuleButton';
import { Brain, Box, Mic, Shield, Database, Cpu, Settings, Activity } from 'lucide-react';

export const CommandCenter: React.FC = () => {
  const [activeMod, setActiveMod] = useState<string | null>(null);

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

  const handleModuleClick = (id: string, label: string) => {
    setActiveMod(id);
    alert(`⚡ [JASPER OS]: تم تفعيل وحدة الـ [${label}] بنجاح يا أستاذ يوسف! جاري الانتقال للبروتوكول...`);
  };

  return (
    <div className="min-h-screen bg-black text-white font-mono relative overflow-hidden flex flex-col items-center justify-center p-4">
      {/* شريط الحالة العلوي */}
      <div className="absolute top-0 left-0 right-0 p-4 bg-black/70 backdrop-blur-md border-b border-cyan-500/30 z-20">
        <div className="flex justify-between items-center max-w-7xl mx-auto">
          <div className="flex items-center gap-3">
            <div className="w-3 h-3 bg-green-500 rounded-full animate-pulse shadow-[0_0_10px_#00ff88]" />
            <span className="orbitron text-cyan-400 text-xs md:text-sm tracking-widest">JASPER // STARK COMMAND OS v3.0</span>
          </div>
          <div className="orbitron text-cyan-400 text-xs md:text-sm">{new Date().toLocaleTimeString()}</div>
        </div>
      </div>

      {/* منطقة العرض المركزية (مضبوطة بالمقاس الآمن للشاشات) */}
      <div className="relative w-full max-w-[700px] h-[550px] flex items-center justify-center my-auto">
        {/* الـ Arc Reactor في المنتصف */}
        <div className="absolute z-10">
          <ArcReactor isAwake={true} isTalking={activeMod !== null} size={220} />
        </div>

        {/* حلقة الـ 8 Modules المدارية (مقاس آمن متناسب مع الشاشة) */}
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          {modules.map((mod, i) => {
            const angle = (i / modules.length) * Math.PI * 2 - Math.PI / 2;
            const radius = 230; // مسافة آمنة تمنع قص الأزرار في أطراف الشاشة
            const x = Math.cos(angle) * radius; 
            const y = Math.sin(angle) * radius;
            return (
              <motion.div 
                key={mod.id} 
                className="absolute pointer-events-auto" 
                style={{ left: `calc(50% + ${x}px - 40px)`, top: `calc(50% + ${y}px - 40px)` }} 
                initial={{ opacity: 0, scale: 0 }} 
                animate={{ opacity: 1, scale: 1 }} 
                transition={{ delay: i * 0.06 }}
              >
                <ModuleButton 
                  icon={mod.icon} 
                  label={mod.label} 
                  color={mod.color} 
                  onClick={() => handleModuleClick(mod.id, mod.label)} 
                />
              </motion.div>
            );
          })}
        </div>
      </div>

      {/* رسالة الترحيب في الأسفل */}
      <motion.div className="absolute bottom-6 left-0 right-0 text-center pointer-events-none z-20" initial={{ opacity: 0, y: 15 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.5 }}>
        <h1 className="text-xl md:text-2xl orbitron text-cyan-400 mb-1 tracking-widest drop-shadow-[0_0_10px_rgba(0,217,255,0.5)]">WELCOME BACK, SIR</h1>
        <p className="text-gray-400 text-[11px] md:text-xs tracking-wider">All holographic systems & 44 tools fully operational</p>
      </motion.div>
    </div>
  );
};
