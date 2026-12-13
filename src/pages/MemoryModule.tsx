import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Database, Brain, Clock, Search, RefreshCw } from 'lucide-react';
import { useJasperStore, fetchMemory } from '../store/jasperStore';

export const MemoryModule: React.FC = () => {
  const { lang, memory, memoryLoading, setMemoryLoading } = useJasperStore();
  const [searchQuery, setSearchQuery] = useState('');
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);

  useEffect(() => {
    fetchMemory();
    const interval = setInterval(fetchMemory, 30000); // refresh every 30s
    return () => clearInterval(interval);
  }, []);

  const refresh = async () => {
    setMemoryLoading(true);
    await fetchMemory();
    setLastRefresh(new Date());
  };

  // Build memory list from real API data
  const memories: { type: string; text: string; time: string; confidence: number }[] = [];
  
  if (memory) {
    // Facts
    if (memory.facts && typeof memory.facts === 'object') {
      Object.entries(memory.facts).forEach(([key, value]) => {
        memories.push({
          type: 'fact',
          text: `${key}: ${typeof value === 'string' ? value : JSON.stringify(value)}`,
          time: 'stored',
          confidence: 0.95,
        });
      });
    }
    // Lessons
    if (memory.lessons && Array.isArray(memory.lessons)) {
      memory.lessons.slice(-10).forEach((lesson: any) => {
        memories.push({
          type: 'lesson',
          text: typeof lesson === 'string' ? lesson : (lesson.text || lesson.lesson || JSON.stringify(lesson)),
          time: lesson.created_at ? new Date(lesson.created_at).toLocaleDateString() : 'stored',
          confidence: 0.9,
        });
      });
    }
    // Conversations
    if (memory.recent_conversations && Array.isArray(memory.recent_conversations)) {
      memory.recent_conversations.slice(-5).forEach((conv: any) => {
        memories.push({
          type: 'conversation',
          text: typeof conv === 'string' ? conv : (conv.summary || conv.text || JSON.stringify(conv).slice(0, 100)),
          time: conv.timestamp ? new Date(conv.timestamp).toLocaleDateString() : 'recent',
          confidence: 0.85,
        });
      });
    }
  }

  // Filter by search
  const filtered = searchQuery 
    ? memories.filter(m => m.text.toLowerCase().includes(searchQuery.toLowerCase()))
    : memories;

  const stats = {
    totalMemories: memories.length,
    facts: memory?.facts ? Object.keys(memory.facts).length : 0,
    conversations: memory?.recent_conversations?.length || 0,
    lessons: memory?.lessons?.length || 0,
    lastAccess: lastRefresh ? lastRefresh.toLocaleTimeString() : '—',
  };

  return (
    <div className="max-w-4xl mx-auto p-4">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <Database size={20} className="text-purple-400" />
          <h2 className="orbitron text-sm tracking-widest text-purple-300">MEMORY CORE</h2>
          <span className={`w-2 h-2 rounded-full ${memoryLoading ? 'bg-yellow-400 animate-pulse' : memory ? 'bg-green-400' : 'bg-red-400'}`} />
        </div>
        <button
          onClick={refresh}
          className="flex items-center gap-1 text-xs text-gray-400 hover:text-purple-300 transition-colors"
        >
          <RefreshCw size={12} className={memoryLoading ? 'animate-spin' : ''} />
          {lang === 'ar' ? 'تحديث' : 'Refresh'}
        </button>
      </div>
      
      {/* Search */}
      <div className="mb-4">
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder={lang === 'ar' ? 'ابحث في الذكريات...' : 'Search memories...'}
          className="w-full p-3 bg-black/40 border border-purple-500/20 rounded-lg text-sm text-gray-200 placeholder-gray-600 focus:outline-none focus:border-purple-500/50"
        />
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
          {lang === 'ar' ? 'الذكريات' : 'Memories'}
          {searchQuery && <span className="text-gray-500 ml-2">({filtered.length})</span>}
        </h3>
        
        {memoryLoading && !memory && (
          <div className="p-6 text-center text-gray-500 text-sm">
            {lang === 'ar' ? 'جاري تحميل الذكريات...' : 'Loading memories...'}
          </div>
        )}
        
        {!memoryLoading && filtered.length === 0 && (
          <div className="p-6 text-center text-gray-500 text-sm">
            {lang === 'ar' ? 'مفيش ذكريات محفوظة لسه' : 'No memories stored yet'}
          </div>
        )}
        
        {filtered.map((mem, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: Math.min(i * 0.05, 0.5) }}
            className="p-3 bg-black/30 border border-purple-500/10 rounded-lg flex items-center justify-between"
          >
            <div className="flex items-center gap-3 flex-1 min-w-0">
              <span className={`w-2 h-2 rounded-full flex-shrink-0 ${
                mem.type === 'fact' ? 'bg-blue-400' : 
                mem.type === 'conversation' ? 'bg-green-400' : 'bg-yellow-400'
              }`} />
              <span className="text-sm text-gray-200 truncate">{mem.text}</span>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0 ml-2">
              <span className="text-[10px] text-gray-600">{mem.time}</span>
              <span className="text-[10px] text-purple-400">{Math.round(mem.confidence * 100)}%</span>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
};
