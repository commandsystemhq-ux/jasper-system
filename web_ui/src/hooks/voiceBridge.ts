/**
 * voiceBridge.ts — a tiny decoupling bus between the store and the voice engine.
 *
 * useJasperStore.ts must NOT import useVoice.ts (useVoice.ts imports the store
 * → circular dependency, which forced a Vite dynamic-import warning).
 * Instead: useVoice.ts REGISTERS its real functions here at module load, and
 * the store (or any other module) calls the bridge. Zero circularity, zero
 * dynamic imports.
 */
type SpeakFn = (text: string, lang?: string) => Promise<void> | void;
type StopFn = () => void;

const handlers: { speak: SpeakFn | null; stop: StopFn | null } = { speak: null, stop: null };

export function registerVoiceBridge(h: { speak?: SpeakFn; stop?: StopFn } = {}): void {
  if (h.speak) handlers.speak = h.speak;
  if (h.stop) handlers.stop = h.stop;
}

/** Speak text (server TTS → browser fallback). No-op if the engine isn't loaded yet. */
export function voiceSpeak(text: string, lang = 'ar'): Promise<void> {
  if (!handlers.speak) return Promise.resolve();
  return Promise.resolve(handlers.speak(text, lang));
}

/** Instantly stop JASPER's speech (Barge-In / user cancel). */
export function voiceStop(): void {
  if (handlers.stop) {
    try {
      handlers.stop();
    } catch {
      /* swallow */
    }
  }
}
