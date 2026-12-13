import React from 'react';
import { motion } from 'framer-motion';
import { Activity, BarChart3, PieChart, LineChart } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const AnalyticsModule: React.FC = () => {
  const { lang, stats } = useJasperStore();
  
  const metrics = [
    { label: lang === 'ar' ? 'استهلاك GPU' : 'GPU Usage', value: stats.gpuUsage, max: 100, unit: '%', color: '#00d9ff' },
    { label: lang === 'ar' ? 'الحرارة' : 'Temperature', value: stats.gpuTemp, max: 90, unit: '°C', color: '#ffaa00' },
    { label: lang === 'ar' ? 'استهلاك VRAM' : 'VRAM Usage', value: Math.round(stats.vramUsed / stats.vramTotal * 100), max: 100, unit: '%', color: '#aa00ff' },
    { label: lang === 'ar' ? 'حمل المعالج' : 'CPU Load', value: stats.cpuLoad, max: 100, unit: '%', color: '#00ff88' },
  ];
  
  return (
    <div className="max-w-4xl mx-auto p-4">
      <div className="flex items-center gap-2 mb-6">
        <Activity size={20} className="text-cyan-300" />
        <h2 className="orbitron text-sm tracking-widest text-cyan-200">ANALYTICS</h2>
      </div>
      
      {/* Metrics Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {metrics.map((m, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="p-4 bg-black/30 border border-cyan-500/10 rounded-lg"
          >
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs text-gray-400">{m.label}</span>
              <span className="orbitron text-sm" style={{ color: m.color }}>{m.value}{m.unit}</span>
            </div>
            <div className="h-2 bg-gray-800 rounded-full overflow-hidden">
              <motion.div
                className="h-full rounded-full"
                style={{ backgroundColor: m.color, boxShadow: `0 0 8px ${m.color}66` }}
                initial={{ width: 0 }}
                animate={{ width: `${Math.min(100, (m.value / m.max) * 100)}%` }}
                transition={{ duration: 1.2, ease: 'easeOut' }}
              />
            </div>
          </motion.div>
        ))}
      </div>
      
      {/* Performance Chart Placeholder */}
      <div className="p-4 bg-black/30 border border-cyan-500/10 rounded-lg">
        <div className="flex items-center gap-2 mb-4">
          <LineChart size={14} className="text-cyan-400" />
          <h3 className="orbitron text-xs text-cyan-300 tracking-wider">
            {lang === 'ar' ? 'أداء آخر 24 ساعة' : '24h Performance'}
          </h3>
        </div>
        <div className="h-32 flex items-end gap-1">
          {Array.from({ length: 24 }, (_, i) => {
            const h = 30 + Math.sin(i * 0.5) * 25 + Math.random() * 20;
            return (
              <motion.div
                key={i}
                className="flex-1 rounded-t"
                style={{ backgroundColor: 'rgba(0, 217, 255, 0.3)' }}
                initial={{ height: 0 }}
                animate={{ height: `${h}%` }}
                transition={{ delay: i * 0.03, duration: 0.5 }}
              />
            );
          })}
        </div>
        <div className="flex justify-between mt-2 text-[9px] text-gray-600">
          <span>00:00</span>
          <span>06:00</span>
          <span>12:00</span>
          <span>18:00</span>
          <span>24:00</span>
        </div>
      </div>
    </div>
  );
};
