/**
 * @architecture ModuleRing Component
 * @description Renders 8 interconnected subsystem nodes orbiting the Arc Reactor.
 * Hovering or clicking any node reveals its live health and switches the active view.
 */
import React from 'react';
import { 
  Box, Database, ShieldCheck, Cpu, Activity, 
  Terminal, Smartphone, Settings 
} from 'lucide-react';

export const MODULES = [
  { id: 'workshop', label: 'الورشة 3D', icon: Box, color: 'text-stark-cyan', border: 'border-stark-cyan', desc: 'Hologram & CAD Studio' },
  { id: 'memory', label: 'الذاكرة', icon: Database, color: 'text-stark-gold', border: 'border-stark-gold', desc: 'ChromaDB & Timeline' },
  { id: 'security', label: 'الأمان', icon: ShieldCheck, color: 'text-stark-green', border: 'border-stark-green', desc: '7-Layer Defense Matrix' },
  { id: 'swarm', label: 'الوكلاء', icon: Cpu, color: 'text-stark-purple', border: 'border-stark-purple', desc: 'Multi-Agent Swarm' },
  { id: 'analytics', label: 'التقارير', icon: Activity, color: 'text-blue-400', border: 'border-blue-400', desc: 'System Health & Metrics' },
  { id: 'training', label: 'التدريب', icon: Terminal, color: 'text-pink-400', border: 'border-pink-400', desc: 'LoRA Fine-Tuning Lab' },
  { id: 'iphone', label: 'الآيفون', icon: Smartphone, color: 'text-emerald-400', border: 'border-emerald-400', desc: 'Shortcuts & Mobile Bridge' },
  { id: 'config', label: 'الإعدادات', icon: Settings, color: 'text-slate-400', border: 'border-slate-400', desc: 'Constitution & Preferences' }
];

export default function ModuleRing({ activeModule, onSelectModule }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 max-w-4xl w-full px-4">
      {MODULES.map((m) => {
        const Icon = m.icon;
        const isSelected = activeModule === m.id;
        return (
          <button
            key={m.id}
            onClick={() => onSelectModule(m.id)}
            className={`stark-glass p-4 rounded-xl flex flex-col items-center text-center transition-all duration-300 transform hover:-translate-y-1 hover:border-stark-cyan ${
              isSelected ? 'border-stark-cyan shadow-[0_0_20px_rgba(0,217,255,0.3)] bg-stark-cyan/10' : ''
            }`}
          >
            <div className={`p-3 rounded-lg bg-black/50 mb-2 ${m.color}`}>
              <Icon className="w-6 h-6" />
            </div>
            <span className="font-tech font-bold text-base tracking-wide text-slate-100">{m.label}</span>
            <span className="text-[11px] text-slate-400 mt-1 font-sans">{m.desc}</span>
          </button>
        );
      })}
    </div>
  );
}
