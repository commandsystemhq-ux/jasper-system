/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        'jasper-black': '#0a0a0a', 'jasper-cyan': '#00d9ff', 'jasper-red': '#ff3366',
        'jasper-green': '#00ff88', 'jasper-gold': '#ffaa00', 'jasper-purple': '#aa00ff',
      },
      fontFamily: { 'orbitron': ['Orbitron', 'sans-serif'], 'inter': ['Inter', 'sans-serif'] },
    },
  },
  plugins: [],
}
