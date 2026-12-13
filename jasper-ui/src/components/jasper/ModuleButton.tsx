import React from 'react';
import { motion } from 'framer-motion';
import type { LucideIcon } from 'lucide-react';

interface ModuleButtonProps { icon: LucideIcon; label: string; color: string; onClick?: () => void; }

export const ModuleButton: React.FC<ModuleButtonProps> = ({ icon: Icon, label, color, onClick }) => {
  return (
    <motion.button 
      className="relative w-24 h-24 rounded-full backdrop-blur-md border-2 flex flex-col items-center justify-center transition-all cursor-pointer"
      style={{ borderColor: color, backgroundColor: 'rgba(0, 0, 0, 0.85)', boxShadow: `0 0 15px ${color}55` }}
      onClick={onClick}
      whileHover={{ scale: 1.12, boxShadow: `0 0 35px ${color}, 0 0 70px ${color}88` }}
      whileTap={{ scale: 0.95 }}
    >
      <Icon size={26} style={{ color }} />
      <span className="block mt-1 text-[10px] orbitron font-bold tracking-wider" style={{ color }}>{label}</span>
    </motion.button>
  );
};
