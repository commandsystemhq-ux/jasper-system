/**
 * voiceBridge — a tiny decoupling bus between the store and the voice engine.
 *
 * useJasperStore.js must NOT import useVoice.js (useVoice.js imports the store
 * → circular dependency, which forced a Vite dynamic-import warning).
 * Instead: useVoice.js REGISTERS its real functions here at module load, and
 * the store (or any other module) calls the bridge. Zero circularity, zero
 * dynamic imports.
 */
const handlers = { speak: null, stop: null };

export function registerVoiceBridge(h = {}) {
  if (h.speak) handlers.speak = h.speak;
  if (h.stop) handlers.stop = h.stop;
}

/** Speak text (server TTS → browser fallback). No-op if the engine isn't loaded yet. */
export function voiceSpeak(text, lang = 'ar') {
  if (!handlers.speak) return Promise.resolve();
  return handlers.speak(text, lang);
}

/** Instantly stop JASPER's speech (Barge-In / user cancel). */
export function voiceStop() {
  if (handlers.stop) {
    try { handlers.stop(); } catch {}
  }
}
