/**
 * @architecture ArcReactor Core Component
 * @description The emotional & visual anchor of JASPER.
 * Features:
 * - Counter-rotating segmented magnetic rings
 * - Concentric energy copper coils
 * - Pulsing palladium core with reactive glow
 * - Can sync pulse scale to speech/audio volume
 */
import React from 'react';

export default function ArcReactor({ isActive = true, statusText = 'ONLINE', onClick }) {
  return (
    <div 
      onClick={onClick}
      className="relative flex flex-col items-center justify-center cursor-pointer group"
      title="Arc Reactor Core // Click for Diagnostic"
    >
      {/* Outer Glow Halo */}
      <div className="absolute w-64 h-64 rounded-full bg-stark-cyan/15 blur-2xl group-hover:bg-stark-cyan/25 transition-all duration-700" />
      
      {/* Central Assembly */}
      <div className="relative w-48 h-48 rounded-full border-2 border-stark-cyan/40 bg-black/80 flex items-center justify-center shadow-[0_0_30px_rgba(0,217,255,0.25)]">
        
        {/* Ring 1 - Clockwise segmented rotor */}
        <div className="absolute inset-2 rounded-full border-2 border-dashed border-stark-cyan/50 animate-spin-slow" />
        
        {/* Ring 2 - Counter-Clockwise segmented ring */}
        <div className="absolute inset-5 rounded-full border border-stark-gold/40 animate-spin-reverse" />
        
        {/* Segmented Coil Marks (10 coils around the ring) */}
        {[...Array(10)].map((_, i) => (
          <div
            key={i}
            className="absolute w-2 h-4 bg-gradient-to-t from-stark-gold to-stark-cyan rounded-sm opacity-70 group-hover:opacity-100 transition-opacity"
            style={{
              transform: `rotate(${i * 36}deg) translateY(-78px)`
            }}
          />
        ))}

        {/* Central Core Triangle / Capsule */}
        <div className="relative w-20 h-20 rounded-full bg-gradient-to-br from-cyan-300 via-stark-cyan to-blue-600 flex items-center justify-center animate-pulse-glow shadow-[0_0_25px_#00d9ff]">
          <div className="w-14 h-14 rounded-full border-2 border-white/80 bg-black/40 flex items-center justify-center">
            <div className="w-8 h-8 rounded-full bg-white shadow-[0_0_15px_#fff]" />
          </div>
        </div>
      </div>

      {/* Core Telemetry Tag */}
      <div className="mt-4 flex items-center gap-2 font-sci text-xs tracking-widest text-stark-cyan stark-glow-text">
        <span className="w-2 h-2 rounded-full bg-stark-green animate-ping" />
        <span>CORE // {statusText}</span>
      </div>
    </div>
  );
}
