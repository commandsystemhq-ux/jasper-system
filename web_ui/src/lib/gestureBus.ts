/**
 * gestureBus.ts — tiny pub/sub so the global gesture hook (App.tsx) can
 * forward gestures to whichever page needs them (e.g. HologramWorkshop)
 * without prop-drilling or store churn.
 */
export type Gesture = { type: string; [key: string]: unknown };
type Listener = (g: Gesture) => void;

const listeners = new Set<Listener>();

export const gestureBus = {
  on(fn: Listener): () => void {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
  emit(g: Gesture): void {
    listeners.forEach((fn) => {
      try {
        fn(g);
      } catch {
        /* listener error must never break the bus */
      }
    });
  },
};
