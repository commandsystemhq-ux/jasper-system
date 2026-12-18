/**
 * tailwind.config.js — JASPER Design Tokens.
 *
 * SINGLE SOURCE OF TRUTH for the visual identity. Components must use these
 * tokens (e.g. `text-arc`, `bg-void`) and NEVER hard-code hex values.
 * If a new colour is needed, add it HERE first.
 */
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        void: '#0a0a0a', // page background
        panel: '#0f1418', // card / panel surface
        line: '#12323b', // dim borders
        arc: {
          DEFAULT: '#00d9ff', // signature Arc Reactor cyan
          dim: '#0891b2',
          glow: '#7df3ff',
        },

        ok: '#00ff88',
        warn: '#ffaa00',
        danger: '#ff3366',
        philosopher: '#aa00ff',
      },
      fontFamily: {
        // Orbitron = headings / HUD labels, Rajdhani = secondary display,
        // Inter/Cairo = body, Share Tech Mono = data & code.
        hud: ['Orbitron', 'Rajdhani', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['Rajdhani', 'Orbitron', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        body: ['Inter', 'Cairo', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"Share Tech Mono"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        arc: '0 0 12px rgba(0,217,255,.55), 0 0 40px rgba(0,217,255,.25)',
        'arc-sm': '0 0 8px rgba(0,217,255,.45)',
        danger: '0 0 12px rgba(255,59,78,.55)',
      },
      keyframes: {
        // Cinematic heartbeat: fast "thump", short rest, softer second thump.
        arcpulse: {
          '0%, 100%': { transform: 'scale(1)', opacity: '.85' },
          '12%': { transform: 'scale(1.06)', opacity: '1' },
          '24%': { transform: 'scale(1)', opacity: '.88' },
          '36%': { transform: 'scale(1.03)', opacity: '.95' },
          '50%': { transform: 'scale(1)', opacity: '.85' },
        },
        spinSlow: { to: { transform: 'rotate(360deg)' } },
        spinRev: { to: { transform: 'rotate(-360deg)' } },
        flicker: {
          '0%, 100%': { opacity: '1' },
          '92%': { opacity: '1' },
          '94%': { opacity: '.6' },
          '96%': { opacity: '1' },
          '98%': { opacity: '.75' },
        },
        scan: {
          '0%': { transform: 'translateY(-100%)' },
          '100%': { transform: 'translateY(100vh)' },
        },
      },
      animation: {
        arcpulse: 'arcpulse 2.4s ease-in-out infinite',
        'spin-slow': 'spinSlow 40s linear infinite',
        'spin-rev': 'spinRev 55s linear infinite',
        flicker: 'flicker 6s linear infinite',
        scan: 'scan 7s linear infinite',
      },
    },
  },
  plugins: [],
};
