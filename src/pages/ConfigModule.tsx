import React from 'react';
import { motion } from 'framer-motion';
import { Settings, Globe, Volume2, Eye, Brain, Shield } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const ConfigModule: React.FC = () => {
  const { lang, toggleLang, mood, setMood } = useJasperStore();
  
  const settings = [
    { icon: Globe, name: lang === 'ar' ? 'اللغة' : 'Language', value: lang === 'ar' ? 'العربية (AR)' : 'English (EN)', action: toggleLang },
    { icon: Volume2, name: lang === 'ar' ? 'الصوت' : 'Voice', value: lang === 'ar' ? 'edge-tts مصري' : 'edge-tts Egyptian', action: null },
    { icon: Brain, name: lang === 'ar' ? 'الدماغ' : 'Brain', value: 'Qwen3.8-27B + LoRA', action: null },
    { icon: Eye, name: lang === 'ar' ? 'الرؤية' : 'Vision', value: 'MediaPipe + Qwen-VL', action: null },
    { icon: Shield, name: lang === 'ar' ? 'الأمان' : 'Security', value: 'IRON_GATE Active', action: null },
  ];
  
  const moods = [
    { id: 'calm', label: lang === 'ar' ? 'هادئ' : 'Calm', color: '#00d9ff' },
    { id: 'focused', label: lang === 'ar' ? 'مركّز' : 'Focused', color: '#00ff88' },
    { id: 'playful', label: lang === 'ar' ? 'مرح' : 'Playful', color: '#ffaa00' },
    { id: 'alert', label: lang === 'ar' ? 'تحذير' : 'Alert', color: '#ff3366' },
  ];
  
  return (
    <div className="max-w-3xl mx-auto p-4">
      <div className="flex items-center gap-2 mb-6">
        <Settings size={20} className="text-gray-400" />
        <h2 className="orbitron text-sm tracking-widest text-gray-300">CONFIGURATION</h2>
      </div>
      
      {/* Settings List */}
      <div className="space-y-2 mb-8">
        {settings.map((s, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.08 }}
            className="p-4 bg-black/30 border border-gray-700/30 rounded-lg flex items-center justify-between"
          >
            <div className="flex items-center gap-3">
              <s.icon size={18} className="text-gray-400" />
              <div>
                <h3 className="text-sm text-white">{s.name}</h3>
                <p className="text-[10px] text-gray-500">{s.value}</p>
              </div>
            </div>
            {s.action && (
              <button
                onClick={s.action}
                className="text-[10px] px-3 py-1 border border-cyan-500/30 rounded text-cyan-400 hover:bg-cyan-500/10 transition-all cursor-pointer"
              >
                {lang === 'ar' ? 'تبديل' : 'Toggle'}
              </button>
            )}
          </motion.div>
        ))}
      </div>
      
      {/* Mood Selector */}
      <div className="p-4 bg-black/30 border border-gray-700/30 rounded-lg">
        <h3 className="orbitron text-xs text-gray-300 tracking-wider mb-3">
          {lang === 'ar' ? 'مزاج جاسبر' : 'JASPER Mood'}
        </h3>
        <div className="flex gap-3">
          {moods.map((m) => (
            <button
              key={m.id}
              onClick={() => setMood(m.id as any)}
              className={`flex-1 p-3 rounded-lg border text-center transition-all cursor-pointer ${
                mood === m.id ? 'border-current bg-current/10' : 'border-gray-700/50 hover:border-gray-600'
              }`}
              style={{ color: m.color, backgroundColor: mood === m.id ? `${m.color}15` : 'transparent' }}
            >
              <div className="w-3 h-3 rounded-full mx-auto mb-2" style={{ backgroundColor: m.color, boxShadow: `0 0 6px ${m.color}` }} />
              <span className="text-[10px]">{m.label}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
