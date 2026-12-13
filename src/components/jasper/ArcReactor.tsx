import React from 'react';
import { motion } from 'framer-motion';

interface ArcReactorProps { isAwake?: boolean; isTalking?: boolean; size?: number; }

export const ArcReactor: React.FC<ArcReactorProps> = ({ isAwake = true, isTalking = false, size = 220 }) => {
  return (
    <div className={`relative flex items-center justify-center ${isTalking ? 'reactor-talking' : 'reactor-alive'}`} style={{ width: size, height: size }}>
      {/* Outer glow */}
      <div className="absolute inset-0 rounded-full" style={{ background: `radial-gradient(circle, rgba(0, 217, 255, 0.25) 0%, transparent 65%)`, filter: 'blur(20px)' }} />
      
      {/* Outer ring — hairline */}
      <motion.div 
        className="absolute inset-0 rounded-full" 
        style={{ border: '1px solid rgba(0, 217, 255, 0.6)', boxShadow: `0 0 20px rgba(0, 217, 255, 0.4), inset 0 0 15px rgba(0, 217, 255, 0.1)` }}
        animate={{ rotate: isAwake ? 360 : 0 }} 
        transition={{ duration: 20, repeat: Infinity, ease: 'linear' }} 
      />
      
      {/* Middle ring — hairline, counter-rotate */}
      <motion.div 
        className="absolute rounded-full" 
        style={{ 
          width: '75%', height: '75%', 
          border: '1px solid rgba(0, 217, 255, 0.4)',
          boxShadow: `0 0 12px rgba(0, 217, 255, 0.3)`
        }} 
        animate={{ rotate: isAwake ? -360 : 0 }} 
        transition={{ duration: 14, repeat: Infinity, ease: 'linear' }} 
      />
      
      {/* Inner ring */}
      <motion.div 
        className="absolute rounded-full" 
        style={{ 
          width: '52%', height: '52%', 
          border: '1px solid rgba(0, 217, 255, 0.3)',
          boxShadow: `0 0 8px rgba(0, 217, 255, 0.2)`
        }} 
        animate={{ rotate: isAwake ? 360 : 0 }} 
        transition={{ duration: 8, repeat: Infinity, ease: 'linear' }} 
      />
      
      {/* Core */}
      <div 
        className="absolute rounded-full" 
        style={{ 
          width: '32%', height: '32%',
          background: 'radial-gradient(circle, #ffffff 0%, #00d9ff 40%, rgba(0,217,255,0.3) 100%)',
          boxShadow: `0 0 30px rgba(0,217,255,0.8), 0 0 60px rgba(0,217,255,0.4)`
        }} 
      />
    </div>
  );
};
