/**
 * @architecture CommandCenter Page (Home)
 * @description The core futuristic hub where Arc Reactor meets the subsystem nodes.
 */
import React from 'react';
import ArcReactor from '../components/ArcReactor';
import ModuleRing from '../components/ModuleRing';
import { Activity, ShieldAlert, Cpu } from 'lucide-react';

export default function CommandCenter({ onSelectModule }) {
  return (
    <div className="flex flex-col items-center justify-center min-h-[calc(100vh-80px)] py-8 px-4 relative">
      
      {/* Background Decorative Grid */}
      <div className="absolute inset-0 scanlines opacity-40 pointer-events-none" />

      {/* Greeting Banner */}
      <div className="text-center mb-8 z-10">
        <p className="font-tech text-stark-cyan text-sm tracking-widest uppercase mb-1">
          // BIFROST SYSTEM INTERFACE
        </p>
        <h2 className="font-sci text-2xl md:text-4xl font-black text-slate-100 stark-glow-text">
          أهلاً بك يا سير.. كل الأنظمة مستعدة للعمل
        </h2>
        <p className="text-slate-400 text-sm mt-2 max-w-xl mx-auto font-sans">
          "جاهزون لتغيير العالم اليوم يا يوسف؟ اختر موديول للبدء أو أصدر أمراً صوتياً."
        </p>
      </div>

      {/* The Pulsing Arc Reactor */}
      <div className="my-6 z-10">
        <ArcReactor 
          isActive={true} 
          statusText="PALLADIUM STABLE (100%)" 
          onClick={() => onSelectModule('workshop')}
        />
      </div>

      {/* 8 Interconnected Subsystem Nodes */}
      <div className="z-10 mt-6">
        <ModuleRing activeModule="home" onSelectModule={onSelectModule} />
      </div>

      {/* Quick Telemetry Footnote */}
      <div className="mt-10 flex flex-wrap justify-center gap-6 text-xs font-tech text-slate-400 z-10">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-stark-cyan" />
          <span>VRAM: 32 GB (DUAL T4 STABLE)</span>
        </div>
        <div className="flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-stark-green" />
          <span>SECURITY MATRIX: 7/7 ACTIVE</span>
        </div>
        <div className="flex items-center gap-2">
          <Cpu className="w-4 h-4 text-stark-purple" />
          <span>LLM BRAIN: QWEN 27B ONLINE</span>
        </div>
      </div>
    </div>
  );
}
