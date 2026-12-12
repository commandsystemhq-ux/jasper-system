import React, { useState, useEffect } from 'react';
import Navbar from './components/Navbar';
import CommandCenter from './pages/CommandCenter';

export default function App() {
  const [activePage, setActivePage] = useState('home');

  // الاستماع لاختصار Ctrl+K لفتح حافظة الأوامر
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        alert('⚡ نافذة الأوامر السريعة (Command Palette) جاهزة! جاري ربطها بالمرحلة 1.2');
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-slate-100 flex flex-col font-sans relative">
      <Navbar onCommandPalette={() => alert('⚡ نافذة الأوامر السريعة جاهزة!')} />
      
      <main className="flex-1">
        {activePage === 'home' && (
          <CommandCenter onSelectModule={(mod) => {
            if (['workshop', 'memory', 'security'].includes(mod)) {
              setActivePage(mod);
            } else {
              alert(`🚀 الموديول [${mod}] جاهز للبناء في المرحلة القادمة!`);
            }
          }} />
        )}

        {activePage !== 'home' && (
          <div className="p-8 text-center">
            <button 
              onClick={() => setActivePage('home')}
              className="px-4 py-2 rounded bg-stark-cyan/20 border border-stark-cyan text-stark-cyan font-tech mb-4"
            >
              ⬅️ العودة لـ Command Center
            </button>
            <h2 className="text-xl font-sci text-stark-gold">
              جاري فتح صفحة [{activePage.toUpperCase()}] في الخطوة 1.2 الآن!
            </h2>
          </div>
        )}
      </main>
    </div>
  );
}
