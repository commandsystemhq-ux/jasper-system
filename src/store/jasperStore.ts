import { create } from 'zustand';

export type Mood = 'calm' | 'focused' | 'playful' | 'alert';
export type VoiceState = 'idle' | 'listening' | 'thinking' | 'speaking';
export type Lang = 'ar' | 'en';
export type ConnState = 'disconnected' | 'connecting' | 'connected' | 'error';

interface SystemStats {
  gpuTemp: number;
  gpuUsage: number;
  vramUsed: number;
  vramTotal: number;
  uptime: number;
  cpuLoad: number;
}

interface MemoryData {
  facts: Record<string, any>;
  lessons: any[];
  recent_conversations: any[];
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
  
  // WebSocket
  connState: ConnState;
  setConnState: (s: ConnState) => void;
  wsMessage: string;
  setWsMessage: (m: string) => void;
  
  // Memory
  memory: MemoryData | null;
  setMemory: (m: MemoryData) => void;
  memoryLoading: boolean;
  setMemoryLoading: (b: boolean) => void;
}

// Determine WebSocket URL based on environment
const getWsUrl = (): string => {
  if (import.meta.env.DEV) {
    return 'ws://localhost:8000/ws';
  }
  // Production: use same host with wss
  const host = window.location.host;
  return `wss://${host}/ws`;
};

const getApiBase = (): string => {
  if (import.meta.env.DEV) {
    return 'http://localhost:8000';
  }
  return window.location.origin;
};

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
  
  // WebSocket
  connState: 'disconnected',
  setConnState: (s) => set({ connState: s }),
  wsMessage: '',
  setWsMessage: (m) => set({ wsMessage: m }),
  
  // Memory
  memory: null,
  setMemory: (m) => set({ memory: m }),
  memoryLoading: false,
  setMemoryLoading: (b) => set({ memoryLoading: b }),
}));

// WebSocket manager
let ws: WebSocket | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 5;

export const connectWebSocket = (): void => {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  
  const state = useJasperStore.getState();
  state.setConnState('connecting');
  
  const url = getWsUrl();
  ws = new WebSocket(url);
  
  ws.onopen = () => {
    reconnectAttempts = 0;
    useJasperStore.getState().setConnState('connected');
    useJasperStore.getState().setStatusMsg('WebSocket connected');
  };
  
  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      const store = useJasperStore.getState();
      
      if (data.type === 'stats') {
        store.setStats(data.stats);
      } else if (data.type === 'transcript') {
        store.setTranscript(data.text);
      } else if (data.type === 'response') {
        store.setResponse(data.text);
      } else if (data.type === 'voice_state') {
        store.setVoiceState(data.state);
      } else if (data.type === 'mood') {
        store.setMood(data.mood);
      } else {
        store.setWsMessage(event.data);
      }
    } catch {
      useJasperStore.getState().setWsMessage(event.data);
    }
  };
  
  ws.onclose = () => {
    useJasperStore.getState().setConnState('disconnected');
    if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
      reconnectAttempts++;
      const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 30000);
      reconnectTimer = setTimeout(() => connectWebSocket(), delay);
    }
  };
  
  ws.onerror = () => {
    useJasperStore.getState().setConnState('error');
  };
};

export const disconnectWebSocket = (): void => {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  reconnectAttempts = MAX_RECONNECT_ATTEMPTS; // prevent reconnect
  if (ws) {
    ws.close();
    ws = null;
  }
  useJasperStore.getState().setConnState('disconnected');
};

export const sendWsMessage = (msg: object): void => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(msg));
  }
};

// Memory API
export const fetchMemory = async (): Promise<void> => {
  const store = useJasperStore.getState();
  store.setMemoryLoading(true);
  try {
    const base = getApiBase();
    const res = await fetch(`${base}/api/memory`);
    if (res.ok) {
      const data = await res.json();
      store.setMemory(data);
    }
  } catch (e) {
    console.error('Memory fetch failed:', e);
  } finally {
    store.setMemoryLoading(false);
  }
};

// Status API
export const fetchStatus = async (): Promise<void> => {
  try {
    const base = getApiBase();
    const res = await fetch(`${base}/api/status`);
    if (res.ok) {
      const data = await res.json();
      const store = useJasperStore.getState();
      if (data.stats) store.setStats(data.stats);
    }
  } catch (e) {
    console.error('Status fetch failed:', e);
  }
};
