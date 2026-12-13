import React from 'react';
import { motion } from 'framer-motion';
import { Cpu, TrendingUp, Award, FlaskConical } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const TrainingModule: React.FC = () => {
  const { lang } = useJasperStore();
  
  const trainingStats = {
    currentModel: 'Qwen3.8-27B (Q4_K_M)',
    adapter: 'jasper-brain LoRA',
    lastTraining: '2026-12-13 19:32',
    epochs: 3,
    loss: 0.847,
    accuracy: 94.2,
  };
  
  const pipeline = [
    { step: lang === 'ar' ? 'جمع التتبعات' : 'Trace Collection', status: 'done', progress: 100 },
    { step: lang === 'ar' ? 'تدريب LoRA' : 'LoRA Training', status: 'done', progress: 100 },
    { step: lang === 'ar' ? 'اختبار الامتحان الشخصي' : 'Personal Exam', status: 'active', progress: 78 },
    { step: lang === 'ar' ? 'دمج الفائز' : 'Merge Winner', status: 'pending', progress: 0 },
  ];
  
  return (
    <div className="max-w-4xl mx-auto p-4">
      <div className="flex items-center gap-2 mb-6">
        <Cpu size={20} className="text-red-400" />
        <h2 className="orbitron text-sm tracking-widest text-red-300">TRAINING LAB</h2>
      </div>
      
      {/* Model Info */}
      <div className="p-4 bg-black/30 border border-red-500/15 rounded-lg mb-6">
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          <div>
            <p className="text-[10px] text-gray-500 mb-1">{lang === 'ar' ? 'الموديل الحالي' : 'Current Model'}</p>
            <p className="text-sm text-white">{trainingStats.currentModel}</p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 mb-1">{lang === 'ar' ? 'المحول' : 'Adapter'}</p>
            <p className="text-sm text-white">{trainingStats.adapter}</p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 mb-1">{lang === 'ar' ? 'آخر تدريب' : 'Last Training'}</p>
            <p className="text-sm text-white">{trainingStats.lastTraining}</p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 mb-1">Loss</p>
            <p className="text-sm text-green-400">{trainingStats.loss}</p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 mb-1">{lang === 'ar' ? 'الدقة' : 'Accuracy'}</p>
            <p className="text-sm text-cyan-400">{trainingStats.accuracy}%</p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 mb-1">Epochs</p>
            <p className="text-sm text-white">{trainingStats.epochs}</p>
          </div>
        </div>
      </div>
      
      {/* Pipeline */}
      <div className="space-y-3">
        <h3 className="orbitron text-xs text-red-300 tracking-wider">
          {lang === 'ar' ? 'خط التدريب' : 'Training Pipeline'}
        </h3>
        {pipeline.map((p, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.1 }}
            className="p-3 bg-black/30 border border-red-500/10 rounded-lg"
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-gray-200">{p.step}</span>
              <span className={`text-[10px] px-2 py-0.5 rounded-full ${
                p.status === 'done' ? 'bg-green-500/10 text-green-400' :
                p.status === 'active' ? 'bg-yellow-500/10 text-yellow-400' :
                'bg-gray-500/10 text-gray-400'
              }`}>
                {p.status === 'done' ? '✓' : p.status === 'active' ? '...' : '—'}
              </span>
            </div>
            <div className="h-1.5 bg-gray-800 rounded-full overflow-hidden">
              <motion.div
                className="h-full rounded-full"
                style={{ backgroundColor: p.status === 'done' ? '#00ff88' : p.status === 'active' ? '#ffaa00' : '#333' }}
                initial={{ width: 0 }}
                animate={{ width: `${p.progress}%` }}
                transition={{ duration: 1, delay: 0.5 }}
              />
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
};
