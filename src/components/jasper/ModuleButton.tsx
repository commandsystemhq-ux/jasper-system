import React from 'react';
import { motion } from 'framer-motion';
import type { LucideIcon } from 'lucide-react';

interface ModuleButtonProps { icon: LucideIcon; label: string; color: string; onClick?: () => void; }

export const ModuleButton: React.FC<ModuleButtonProps> = ({ icon: Icon, label, color, onClick }) => {
  return (
    <motion.button 
      className="relative w-20 h-20 chamfer-sm backdrop-blur-md flex flex-col items-center justify-center transition-all cursor-pointer"
      style={{ 
        border: `1px solid ${color}44`,
        backgroundColor: 'rgba(0, 0, 0, 0.9)',
        boxShadow: `0 0 12px ${color}33, inset 0 0 20px ${color}08`
      }}
      onClick={onClick}
      whileHover={{ scale: 1.08, boxShadow: `0 0 25px ${color}66, 0 0 50px ${color}22, inset 0 0 30px ${color}15` }}
      whileTap={{ scale: 0.95 }}
    >
      <Icon size={22} style={{ color }} />
      <span className="block mt-1 text-[9px] orbitron font-bold tracking-wider" style={{ color }}>{label}</span>
    </motion.button>
  );
};
