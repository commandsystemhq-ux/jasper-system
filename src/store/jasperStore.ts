import { create } from 'zustand';

export type Mood = 'calm' | 'focused' | 'playful' | 'alert';
export type VoiceState = 'idle' | 'listening' | 'thinking' | 'speaking';
export type Lang = 'ar' | 'en';

interface SystemStats {
  gpuTemp: number;
  gpuUsage: number;
  vramUsed: number;
  vramTotal: number;
  uptime: number;
  cpuLoad: number;
}

interface JasperState {
  // Core
  activeModule: string;
  setModule: (id: string) => void;
  
  // Mood
  mood: Mood;
  setMood: (m: Mood) => void;
  
  // Voice
  voiceState: VoiceState;
  setVoiceState: (s: VoiceState) => void;
  transcript: string;
  setTranscript: (t: string) => void;
  response: string;
  setResponse: (r: string) => void;
  
  // Language
  lang: Lang;
  toggleLang: () => void;
  
  // System
  stats: SystemStats;
  setStats: (s: SystemStats) => void;
  
  // Status messages
  statusMsg: string;
  setStatusMsg: (m: string) => void;
  
  // Command palette
  paletteOpen: boolean;
  setPalette: (open: boolean) => void;
}

export const useJasperStore = create<JasperState>((set) => ({
  activeModule: 'command',
  setModule: (id) => set({ activeModule: id }),
  
  mood: 'calm',
  setMood: (m) => set({ mood: m }),
  
  voiceState: 'idle',
  setVoiceState: (s) => set({ voiceState: s }),
  transcript: '',
  setTranscript: (t) => set({ transcript: t }),
  response: '',
  setResponse: (r) => set({ response: r }),
  
  lang: 'ar',
  toggleLang: () => set((s) => ({ lang: s.lang === 'ar' ? 'en' : 'ar' })),
  
  stats: {
    gpuTemp: 43,
    gpuUsage: 96,
    vramUsed: 19113,
    vramTotal: 46068,
    uptime: 0,
    cpuLoad: 0,
  },
  setStats: (s) => set({ stats: s }),
  
  statusMsg: 'All systems operational',
  setStatusMsg: (m) => set({ statusMsg: m }),
  
  paletteOpen: false,
  setPalette: (open) => set({ paletteOpen: open }),
}));
