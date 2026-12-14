/**
 * gestureBus.js — tiny pub/sub so the global gesture hook (App.jsx) can
 * forward gestures to whichever page needs them (e.g. HologramWorkshop)
 * without prop-drilling or store churn.
 */
const listeners = new Set();

export const gestureBus = {
  on(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
  emit(g) {
    listeners.forEach((fn) => {
      try { fn(g); } catch {}
    });
  },
};
