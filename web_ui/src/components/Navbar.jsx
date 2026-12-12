/**
 * @architecture Navbar Component
 * @description Sci-fi global navigation bar with live telemetry and Youssef authority tag.
 */
import React, { useState, useEffect } from 'react';
import { Shield, Radio, Terminal as TermIcon } from 'lucide-react';

export default function Navbar({ onCommandPalette }) {
  const [timeStr, setTimeStr] = useState('');

  useEffect(() => {
    const update = () => {
      const now = new Date();
      setTimeStr(now.toLocaleTimeString('ar-EG', { hour12: false }));
    };
    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <header className="w-full stark-glass border-b border-stark-border px-6 py-3 flex items-center justify-between sticky top-0 z-50">
      {/* Brand Identity */}
      <div className="flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-stark-cyan/10 border border-stark-cyan flex items-center justify-center font-sci text-stark-cyan font-black">
          J
        </div>
        <div>
          <h1 className="font-sci text-base font-extrabold tracking-widest text-stark-cyan stark-glow-text">
            J.A.S.P.E.R.
          </h1>
          <p className="text-[10px] text-slate-400 font-tech uppercase tracking-wider">
            STARK PROTOCOL // MARK VIII
          </p>
        </div>
      </div>

      {/* Center Authority Indicator */}
      <div className="hidden md:flex items-center gap-2 px-3 py-1 rounded-full bg-black/60 border border-stark-border text-xs font-tech">
        <Radio className="w-3.5 h-3.5 text-stark-green animate-pulse" />
        <span className="text-slate-300">OPERATOR:</span>
        <span className="text-stark-gold font-bold">YOUSSEF NAGY (FULL AUTHORITY)</span>
      </div>

      {/* Right Controls & Clock */}
      <div className="flex items-center gap-4">
        <button
          onClick={onCommandPalette}
          className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-stark-cyan/10 hover:bg-stark-cyan/20 border border-stark-cyan/40 text-xs font-tech text-stark-cyan transition-all"
        >
          <TermIcon className="w-3.5 h-3.5" />
          <span>الأوامر (Ctrl+K)</span>
        </button>

        <div className="text-right font-tech">
          <div className="text-sm font-bold text-slate-200 tracking-wider">{timeStr}</div>
          <div className="text-[10px] text-stark-green flex items-center justify-end gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-stark-green inline-block" />
            <span>SYSTEM ONLINE</span>
          </div>
        </div>
      </div>
    </header>
  );
}
