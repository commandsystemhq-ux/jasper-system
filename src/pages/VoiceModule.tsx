import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Mic, MicOff, Volume2, VolumeX } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const VoiceModule: React.FC = () => {
  const { lang, voiceState, setVoiceState, transcript, setTranscript, response, setResponse } = useJasperStore();
  const [isMuted, setIsMuted] = useState(false);
  const [waveform, setWaveform] = useState<number[]>(Array(32).fill(0));
  const animRef = useRef<number | null>(null);
  
  // Simulate waveform when listening
  useEffect(() => {
    if (voiceState === 'listening') {
      const animate = () => {
        setWaveform(Array(32).fill(0).map(() => Math.random() * 0.8 + 0.2));
        animRef.current = requestAnimationFrame(animate);
      };
      animate();
    } else {
      if (animRef.current) cancelAnimationFrame(animRef.current);
      setWaveform(Array(32).fill(0));
    }
    return () => { if (animRef.current) cancelAnimationFrame(animRef.current); };
  }, [voiceState]);
  
  const startListening = () => {
    setVoiceState('listening');
    // In production: connect to wake word + VAD + STT pipeline
  };
  
  const stopListening = () => {
    setVoiceState('idle');
  };
  
  const stateColors: Record<string, string> = {
    idle: '#888888',
    listening: '#00ff88',
    thinking: '#ffaa00',
    speaking: '#00d9ff',
  };
  
  return (
    <div className="max-w-2xl mx-auto p-4 flex flex-col items-center">
      <div className="flex items-center gap-2 mb-8">
        <Mic size={20} className="text-green-400" />
        <h2 className="orbitron text-sm tracking-widest text-green-300">VOICE INTERFACE</h2>
      </div>
      
      {/* Status Ring */}
      <div className="relative mb-8">
        <div 
          className="w-32 h-32 rounded-full border-4 flex items-center justify-center transition-all duration-500"
          style={{ 
            borderColor: stateColors[voiceState],
            boxShadow: voiceState !== 'idle' ? `0 0 30px ${stateColors[voiceState]}66, inset 0 0 20px ${stateColors[voiceState]}22` : 'none'
          }}
        >
          {voiceState === 'listening' ? (
            <Mic size={36} className="text-green-400" />
          ) : voiceState === 'thinking' ? (
            <motion.div animate={{ rotate: 360 }} transition={{ duration: 2, repeat: Infinity, ease: 'linear' }}>
              <Volume2 size={36} className="text-yellow-400" />
            </motion.div>
          ) : voiceState === 'speaking' ? (
            <Volume2 size={36} className="text-cyan-400" />
          ) : (
            <MicOff size={36} className="text-gray-500" />
          )}
        </div>
        <motion.span
          className="absolute -bottom-6 left-1/2 -translate-x-1/2 text-[10px] orbitron tracking-wider"
          style={{ color: stateColors[voiceState] }}
        >
          {t(voiceState as any, lang)}
        </motion.span>
      </div>
      
      {/* Waveform */}
      <div className="w-full h-16 flex items-center justify-center gap-[3px] mb-8">
        {waveform.map((h, i) => (
          <motion.div
            key={i}
            className="w-1 rounded-full bg-green-400/60"
            animate={{ height: Math.max(4, h * 50) }}
            transition={{ duration: 0.1 }}
          />
        ))}
      </div>
      
      {/* Transcript */}
      <AnimatePresence>
        {transcript && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="w-full mb-4 p-4 bg-black/40 border border-green-500/20 rounded-lg"
          >
            <p className="text-[10px] text-gray-500 mb-1">{lang === 'ar' ? 'ما سمعته:' : 'Heard:'}</p>
            <p className="text-sm text-white">{transcript}</p>
          </motion.div>
        )}
      </AnimatePresence>
      
      {/* Response */}
      <AnimatePresence>
        {response && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="w-full mb-6 p-4 bg-black/40 border border-cyan-500/20 rounded-lg"
          >
            <p className="text-[10px] text-gray-500 mb-1">{lang === 'ar' ? 'رد جاسبر:' : 'JASPER Response:'}</p>
            <p className="text-sm text-cyan-100">{response}</p>
          </motion.div>
        )}
      </AnimatePresence>
      
      {/* Controls */}
      <div className="flex gap-4">
        <button
          onClick={voiceState === 'listening' ? stopListening : startListening}
          className={`p-4 rounded-full border-2 transition-all cursor-pointer ${
            voiceState === 'listening' 
              ? 'border-green-400 bg-green-500/20 shadow-[0_0_20px_rgba(0,255,136,0.3)]' 
              : 'border-gray-600 hover:border-green-400/50'
          }`}
        >
          {voiceState === 'listening' ? <MicOff size={24} className="text-green-400" /> : <Mic size={24} className="text-gray-400" />}
        </button>
        <button
          onClick={() => setIsMuted(!isMuted)}
          className={`p-4 rounded-full border-2 transition-all cursor-pointer ${
            isMuted ? 'border-red-400 bg-red-500/20' : 'border-gray-600 hover:border-red-400/50'
          }`}
        >
          {isMuted ? <VolumeX size={24} className="text-red-400" /> : <Volume2 size={24} className="text-gray-400" />}
        </button>
      </div>
    </div>
  );
};
