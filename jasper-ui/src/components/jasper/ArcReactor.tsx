import React from 'react';
import { motion } from 'framer-motion';

interface ArcReactorProps { isAwake?: boolean; isTalking?: boolean; size?: number; }

export const ArcReactor: React.FC<ArcReactorProps> = ({ isAwake = true, isTalking = false, size = 220 }) => {
  return (
    <div className={`relative flex items-center justify-center ${isTalking ? 'reactor-talking' : 'reactor-alive'}`} style={{ width: size, height: size }}>
      <div className="absolute inset-0 rounded-full" style={{ background: `radial-gradient(circle, rgba(0, 217, 255, 0.35) 0%, transparent 70%)`, filter: 'blur(22px)' }} />
      <motion.div className="absolute inset-0 rounded-full border-4 border-cyan-400" animate={{ rotate: isAwake ? 360 : 0 }} transition={{ duration: 18, repeat: Infinity, ease: 'linear' }} style={{ boxShadow: `0 0 25px rgba(0, 217, 255, 0.7)` }} />
      <motion.div className="absolute rounded-full border-2 border-cyan-300" style={{ width: '78%', height: '78%', boxShadow: `0 0 18px rgba(0, 217, 255, 0.6)` }} animate={{ rotate: isAwake ? -360 : 0 }} transition={{ duration: 12, repeat: Infinity, ease: 'linear' }} />
      <div className="absolute rounded-full bg-gradient-to-tr from-cyan-500 via-cyan-300 to-white shadow-[0_0_35px_#00d9ff]" style={{ width: '38%', height: '38%' }} />
    </div>
  );
};
