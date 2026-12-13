import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Terminal, Send, ChevronRight } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

interface Message {
  role: 'user' | 'jasper';
  text: string;
  time: string;
}

export const CommandModule: React.FC = () => {
  const { lang, transcript, setTranscript, response, setResponse, voiceState, setVoiceState } = useJasperStore();
  const [messages, setMessages] = useState<Message[]>([
    { role: 'jasper', text: lang === 'ar' ? 'أنا جاهز يا أستاذ. قولي أي حاجة.' : 'I am ready, Sir. Tell me what you need.', time: new Date().toLocaleTimeString() },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  
  const sendMessage = async () => {
    if (!input.trim()) return;
    const userMsg = input.trim();
    setInput('');
    setMessages(prev => [...prev, { role: 'user', text: userMsg, time: new Date().toLocaleTimeString() }]);
    setLoading(true);
    setVoiceState('thinking');
    
    try {
      const res = await fetch('http://localhost:11434/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: 'jasper-brain:latest',
          messages: [
            { role: 'system', content: 'You are JASPER, a brilliant AI assistant. You speak Egyptian Arabic primarily. Be concise, witty, and helpful. Address the user as "يا أستاذ" or "Sir".' },
            { role: 'user', content: userMsg },
          ],
          stream: false,
        }),
      });
      const data = await res.json();
      const reply = data.message?.content || '...';
      setMessages(prev => [...prev, { role: 'jasper', text: reply, time: new Date().toLocaleTimeString() }]);
      setResponse(reply);
    } catch {
      setMessages(prev => [...prev, { role: 'jasper', text: lang === 'ar' ? 'عذرًا، في مشكلة في الاتصال بالدماغ.' : 'Sorry, connection issue with the brain.', time: new Date().toLocaleTimeString() }]);
    }
    
    setLoading(false);
    setVoiceState('idle');
  };
  
  return (
    <div className="max-w-3xl mx-auto p-4 flex flex-col h-[calc(100vh-120px)]">
      {/* Header */}
      <div className="flex items-center gap-2 mb-4">
        <Terminal size={18} className="text-cyan-400" />
        <h2 className="orbitron text-sm tracking-widest text-cyan-300">COMMAND CENTER</h2>
      </div>
      
      {/* Messages */}
      <div className="flex-1 overflow-y-auto space-y-3 mb-4 pr-2">
        {messages.map((msg, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }}
            animate={{ opacity: 1, x: 0 }}
            className={`flex ${msg.role === 'user' ? 'justify-start' : 'justify-end'}`}
          >
            <div className={`max-w-[80%] p-3 rounded-lg text-sm leading-relaxed ${
              msg.role === 'user' 
                ? 'bg-cyan-500/10 border border-cyan-500/20 text-cyan-100' 
                : 'bg-white/5 border border-gray-700/50 text-gray-200'
            }`}>
              <p className="whitespace-pre-wrap">{msg.text}</p>
              <span className="text-[9px] text-gray-600 mt-1 block">{msg.time}</span>
            </div>
          </motion.div>
        ))}
        {loading && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex justify-end">
            <div className="p-3 rounded-lg bg-white/5 border border-gray-700/50">
              <div className="flex gap-1">
                <span className="w-2 h-2 bg-cyan-400 rounded-full animate-bounce" />
                <span className="w-2 h-2 bg-cyan-400 rounded-full animate-bounce [animation-delay:0.1s]" />
                <span className="w-2 h-2 bg-cyan-400 rounded-full animate-bounce [animation-delay:0.2s]" />
              </div>
            </div>
          </motion.div>
        )}
      </div>
      
      {/* Input */}
      <div className="flex gap-2">
        <div className="flex-1 relative">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && sendMessage()}
            placeholder={t('typeCommand', lang)}
            className="w-full bg-black/50 border border-cyan-500/20 rounded-lg px-4 py-3 text-sm text-white placeholder-gray-600 outline-none focus:border-cyan-500/50 focus:shadow-[0_0_15px_rgba(0,217,255,0.1)] transition-all"
            dir={lang === 'ar' ? 'rtl' : 'ltr'}
          />
        </div>
        <button
          onClick={sendMessage}
          disabled={loading}
          className="px-4 py-3 bg-cyan-500/20 border border-cyan-500/30 rounded-lg text-cyan-300 hover:bg-cyan-500/30 transition-all cursor-pointer disabled:opacity-50"
        >
          <Send size={16} />
        </button>
      </div>
    </div>
  );
};
