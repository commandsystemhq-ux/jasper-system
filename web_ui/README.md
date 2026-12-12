# JASPER Web UI (Priority A foundation)

Vite + React 19 + Tailwind 3 + Three.js. Stark Industries HUD (`#0a0a0a` / `#00d9ff`).

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # output in web_ui/dist/
npm run preview  # serve the production build
```

## Architecture (read this before adding pages)

| Path | Role |
|---|---|
| `tailwind.config.js` | **Design tokens** (colors, fonts, glow, keyframes). Never hard-code hex in components. |
| `src/styles/index.css` | Global CSS + reusable classes (`.hud-panel`, `.hud-btn`, `.scanlines`). |
| `src/lib/modules.js` | **Registry of the 8 modules** → drives router, orbit ring, top nav. |
| `src/lib/workshopEngine.js` | Imperative Three.js engine (no React). Created/disposed by the page. |
| `src/lib/memoryStore.js` | Memory data adapter: live `/api/memory` → falls back to labelled sample data. |
| `src/lib/securityModel.js` | Pure security data + `scanText()` (regexes ported from `security_harness.py`). |
| `src/components/` | Shared UI: `ArcReactor`, `OrbitalModules`, `HudPanel`, `Layout`, `ScanlineOverlay`. |
| `src/pages/` | One file per route. Heavy pages are `lazy()`-loaded in `App.jsx`. |

## Patterns to follow

1. **Registry as data** – add a module once in `modules.js`; routes/nav/orbit update automatically.
2. **Engine outside React** – 3D code lives in a class; React only calls its setters and `dispose()`.
3. **Derived data via `useMemo`**, never duplicated into state.
4. **Honest data** – anything not coming from the real backend is badged `SAMPLE DATA`.
5. **Always clean up** – intervals, timeouts, listeners, GPU resources.
6. `HashRouter` is used so `dist/` works on any static host without rewrite rules.

## Next (Priority B)

FastAPI bridge exposing `GET /api/memory` (+ security status), then the 5 remaining module pages
(`Swarm`, `Engineering`, `Night Shift`, `Voice`, `Skills`) currently rendered by `ModulePlaceholder`.
