import React from 'react';
import { motion } from 'framer-motion';
import { ArcReactor } from '../components/jasper/ArcReactor';
import { ModuleButton } from '../components/jasper/ModuleButton';
import { useNavigate } from 'react-router-dom';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';
import { Brain, Box, Mic, Shield, Database, Cpu, Activity, Settings } from 'lucide-react';

export const CommandCenter: React.FC = () => {
  const navigate = useNavigate();
  const { lang, mood } = useJasperStore();
  
  const modules = [
    { id: 'command', path: '/command', icon: Brain, label: t('command', lang), color: '#00d9ff' },
    { id: 'workshop', path: '/workshop', icon: Box, label: t('workshop', lang), color: '#ff00aa' },
    { id: 'voice', path: '/voice', icon: Mic, label: t('voice', lang), color: '#00ff88' },
    { id: 'security', path: '/security', icon: Shield, label: t('security', lang), color: '#ffaa00' },
    { id: 'memory', path: '/memory', icon: Database, label: t('memory', lang), color: '#aa00ff' },
    { id: 'training', path: '/training', icon: Cpu, label: t('training', lang), color: '#ff3366' },
    { id: 'analytics', path: '/analytics', icon: Activity, label: t('analytics', lang), color: '#00ffee' },
    { id: 'config', path: '/config', icon: Settings, label: t('config', lang), color: '#888888' },
  ];
  
  const handleModuleClick = (path: string) => {
    navigate(path);
  };
  
  return (
    <div className="flex flex-col items-center justify-center min-h-[calc(100vh-100px)] p-4">
      {/* Central Reactor */}
      <div className="relative w-full max-w-[600px] h-[450px] flex items-center justify-center">
        <div className="absolute z-10">
          <ArcReactor isAwake={true} isTalking={false} size={180} />
        </div>
        
        {/* Orbiting modules */}
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          {modules.map((mod, i) => {
            const angle = (i / modules.length) * Math.PI * 2 - Math.PI / 2;
            const radius = 190;
            const x = Math.cos(angle) * radius;
            const y = Math.sin(angle) * radius;
            return (
              <motion.div
                key={mod.id}
                className="absolute pointer-events-auto"
                style={{ left: `calc(50% + ${x}px - 36px)`, top: `calc(50% + ${y}px - 36px)` }}
                initial={{ opacity: 0, scale: 0 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ delay: i * 0.08, type: 'spring', stiffness: 200 }}
              >
                <ModuleButton
                  icon={mod.icon}
                  label={mod.label}
                  color={mod.color}
                  onClick={() => handleModuleClick(mod.path)}
                />
              </motion.div>
            );
          })}
        </div>
      </div>
      
      {/* Welcome */}
      <motion.div
        className="text-center mt-4"
        initial={{ opacity: 0, y: 15 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6 }}
      >
        <h1 className="orbitron text-lg md:text-xl text-cyan-400 tracking-[0.3em] drop-shadow-[0_0_10px_rgba(0,217,255,0.5)]">
          {t('welcome', lang)}
        </h1>
        <p className="text-gray-500 text-xs mt-2 tracking-wider">
          {t('allSystems', lang)}
        </p>
      </motion.div>
    </div>
  );
};
