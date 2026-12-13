/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        'jasper-black': '#0a0a0a',
        'jasper-cyan': '#00d9ff',
        'jasper-red': '#ff3366',
        'jasper-green': '#00ff88',
        'jasper-gold': '#ffaa00',
        'jasper-purple': '#aa00ff',
        'jasper-pink': '#ff00aa',
        'jasper-deep-blue': '#0a1f44',
      },
      fontFamily: {
        'orbitron': ['Orbitron', 'sans-serif'],
        'exo': ['Exo 2', 'sans-serif'],
        'mono': ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
