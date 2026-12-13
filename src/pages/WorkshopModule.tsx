import React from 'react';
import { motion } from 'framer-motion';
import { Box, Wrench, Layers, Zap } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const WorkshopModule: React.FC = () => {
  const { lang } = useJasperStore();
  
  const tools = [
    { icon: Box, name: lang === 'ar' ? 'عارض الهولوغرام' : 'Hologram Viewer', desc: lang === 'ar' ? 'عرض 3D تفاعلي' : 'Interactive 3D view', status: 'ready' },
    { icon: Wrench, name: lang === 'ar' ? 'محدد الأجزاء' : 'Part Selector', desc: lang === 'ar' ? 'اختيار وتحرير الأجزاء' : 'Select & edit parts', status: 'ready' },
    { icon: Layers, name: lang === 'ar' ? 'وضع الأشعة' : 'X-Ray Mode', desc: lang === 'ar' ? 'رؤية داخل الهيكل' : 'See inside structure', status: 'ready' },
    { icon: Zap, name: lang === 'ar' ? 'التفكيك' : 'Disassemble', desc: lang === 'ar' ? 'فصل الأجزاء' : 'Separate components', status: 'ready' },
  ];
  
  return (
    <div className="max-w-4xl mx-auto p-4">
      <div className="flex items-center gap-2 mb-6">
        <Box size={20} className="text-pink-400" />
        <h2 className="orbitron text-sm tracking-widest text-pink-300">WORKSHOP</h2>
      </div>
      
      {/* 3D Preview Area */}
      <div className="relative h-[350px] bg-black/40 border border-pink-500/20 rounded-lg mb-6 overflow-hidden">
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="text-center">
            <div className="w-20 h-20 mx-auto mb-4 border-2 border-dashed border-pink-500/30 rounded-lg flex items-center justify-center">
              <Box size={32} className="text-pink-500/50" />
            </div>
            <p className="text-gray-500 text-xs">{lang === 'ar' ? 'منطقة عرض الهولوغرام — سيتم تحميل النموذج هنا' : 'Hologram viewport — model will load here'}</p>
          </div>
        </div>
        {/* Grid overlay */}
        <div className="absolute inset-0 opacity-10" style={{
          backgroundImage: 'linear-gradient(rgba(255,0,170,0.3) 1px, transparent 1px), linear-gradient(90deg, rgba(255,0,170,0.3) 1px, transparent 1px)',
          backgroundSize: '30px 30px'
        }} />
      </div>
      
      {/* Tools Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {tools.map((tool, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="p-4 bg-black/30 border border-pink-500/15 rounded-lg hover:border-pink-500/40 transition-all cursor-pointer group"
          >
            <div className="flex items-center gap-3">
              <tool.icon size={20} className="text-pink-400 group-hover:scale-110 transition-transform" />
              <div className="flex-1">
                <h3 className="text-sm text-white font-medium">{tool.name}</h3>
                <p className="text-[10px] text-gray-500 mt-0.5">{tool.desc}</p>
              </div>
              <span className="text-[9px] px-2 py-0.5 rounded-full bg-green-500/10 text-green-400 border border-green-500/20">
                {t('ready', lang)}
              </span>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
};
