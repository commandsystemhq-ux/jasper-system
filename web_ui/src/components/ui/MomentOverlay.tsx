import { useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Sparkles } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';
import { playHudTone, speakReact } from '../../hooks/useVoice';

/**
 * MomentOverlay — a full-screen celebratory / error flash.
 * Triggered by the store's `moment` field (success or error).
 * Zero hardcoded replies: the line is improvised live via speakReact.
 */
export default function MomentOverlay() {
  const moment = useJasperStore((s) => s.moment);
  useEffect(() => {
    if (!moment) return;
    if (moment.type === 'success') {
      playHudTone('wake');
      speakReact('moment_success', moment.text || 'Well done, Youssef.', 'en');
    } else {
      playHudTone('error');
      speakReact('moment_error', moment.text || 'Something went wrong, Youssef.', 'en');
    }
  }, [moment]);
  return (
    <AnimatePresence>
      {moment && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className={`fixed inset-0 z-50 pointer-events-none flex items-center justify-center ${moment.type === 'error' ? 'bg-rose-600/20' : 'bg-cyan-500/10'}`}
        >
          <motion.div
            initial={{ scale: 0.8 }}
            animate={{ scale: 1 }}
            exit={{ scale: 0.8 }}
            className={`px-8 py-5 border-2 bg-black/90 rounded-lg text-center backdrop-blur-xl ${moment.type === 'error' ? 'border-rose-500 text-rose-300' : 'border-emerald-400 text-emerald-300'}`}
          >
            <Sparkles className="w-8 h-8 mx-auto mb-2" />
            <div className="text-lg font-bold tracking-wide">{moment.text}</div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
