import React from 'react';
import { motion } from 'framer-motion';
import { Database, Brain, Clock, Search } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const MemoryModule: React.FC = () => {
  const { lang } = useJasperStore();
  
  const memories = [
    { type: 'fact', text: lang === 'ar' ? 'يوسف بيحب القهوة العربية' : 'Youssef loves Arabic coffee', time: '2 days ago', confidence: 0.95 },
    { type: 'conversation', text: lang === 'ar' ? 'مناقشة تصميم البراكيت' : 'Bracket design discussion', time: '1 day ago', confidence: 0.88 },
    { type: 'lesson', text: lang === 'ar' ? 'دائماً اختبر قبل ما تنشر' : 'Always test before deploying', time: '3 days ago', confidence: 0.92 },
    { type: 'fact', text: lang === 'ar' ? 'الـ L40S عندها 48GB VRAM' : 'L40S has 48GB VRAM', time: '1 week ago', confidence: 0.99 },
  ];
  
  const stats = {
    totalMemories: 127,
    facts: 45,
    conversations: 52,
    lessons: 30,
    lastAccess: '2 min ago',
  };
  
  return (
    <div className="max-w-4xl mx-auto p-4">
      <div className="flex items-center gap-2 mb-6">
        <Database size={20} className="text-purple-400" />
        <h2 className="orbitron text-sm tracking-widest text-purple-300">MEMORY CORE</h2>
      </div>
      
      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        {[
          { label: lang === 'ar' ? 'إجمالي الذكريات' : 'Total Memories', value: stats.totalMemories, icon: Database },
          { label: lang === 'ar' ? 'حقائق' : 'Facts', value: stats.facts, icon: Brain },
          { label: lang === 'ar' ? 'محادثات' : 'Conversations', value: stats.conversations, icon: Clock },
          { label: lang === 'ar' ? 'دروس' : 'Lessons', value: stats.lessons, icon: Search },
        ].map((s, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: i * 0.1 }}
            className="p-4 bg-black/30 border border-purple-500/15 rounded-lg text-center"
          >
            <s.icon size={16} className="text-purple-400 mx-auto mb-2" />
            <span className="orbitron text-lg text-white block">{s.value}</span>
            <span className="text-[10px] text-gray-500">{s.label}</span>
          </motion.div>
        ))}
      </div>
      
      {/* Memory List */}
      <div className="space-y-2">
        <h3 className="orbitron text-xs text-purple-300 tracking-wider mb-3">
          {lang === 'ar' ? 'أحدث الذكريات' : 'Recent Memories'}
        </h3>
        {memories.map((mem, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.3 + i * 0.1 }}
            className="p-3 bg-black/30 border border-purple-500/10 rounded-lg flex items-center justify-between"
          >
            <div className="flex items-center gap-3">
              <span className={`w-2 h-2 rounded-full ${
                mem.type === 'fact' ? 'bg-blue-400' : 
                mem.type === 'conversation' ? 'bg-green-400' : 'bg-yellow-400'
              }`} />
              <span className="text-sm text-gray-200">{mem.text}</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-gray-600">{mem.time}</span>
              <span className="text-[10px] text-purple-400">{Math.round(mem.confidence * 100)}%</span>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
};
