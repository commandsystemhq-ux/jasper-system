/**
 * vite.config.js — Build configuration for the JASPER Web UI.
 *
 * PATTERN NOTES (for Jasper's learning):
 *  - `base: './'` makes asset URLs relative, so `dist/` can be served from
 *    any sub-path (GitHub Pages, Codespaces port-forward, a Python static server).
 *  - `manualChunks` splits heavy vendors (three.js ≈ 600KB) away from app code
 *    so the Command Center loads fast and 3D code is cached separately.
 */
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    outDir: 'dist',
    chunkSizeWarningLimit: 900,
    rollupOptions: {
      output: {
        // Function form (required by Vite 8 / Rolldown): decide the chunk per module id.
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined;
          if (id.includes('/three/')) return 'three';
          if (/\/(react|react-dom|react-router|react-router-dom|scheduler)\//.test(id)) return 'react';
          return undefined;
        },
      },
    },
  },
});
