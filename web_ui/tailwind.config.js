/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        stark: {
          bg: '#0a0a0a',
          panel: 'rgba(12, 18, 34, 0.82)',
          cyan: '#00d9ff',
          gold: '#ffaa00',
          crimson: '#ff3366',
          green: '#00ff88',
          purple: '#aa00ff',
          border: 'rgba(0, 217, 255, 0.25)'
        }
      },
      fontFamily: {
        sci: ['Orbitron', 'sans-serif'],
        tech: ['Rajdhani', 'sans-serif'],
        sans: ['Inter', 'system-ui', 'sans-serif']
      },
      animation: {
        'spin-slow': 'spin 20s linear infinite',
        'spin-reverse': 'spin 12s linear infinite reverse',
        'pulse-glow': 'pulseGlow 2.5s ease-in-out infinite'
      },
      keyframes: {
        pulseGlow: {
          '0%, 100%': { opacity: '0.9', transform: 'scale(1)', filter: 'drop-shadow(0 0 15px #00d9ff)' },
          '50%': { opacity: '0.6', transform: 'scale(0.97)', filter: 'drop-shadow(0 0 5px #00d9ff)' }
        }
      }
    }
  },
  plugins: []
};
