/**
 * api.ts — Central backend HTTP/WS client for the JASPER web UI.
 *
 * Every page/component talks to the backend THROUGH this module so the
 * endpoint contract lives in ONE place. All calls are defensive: a missing
 * server never throws into the UI — callers receive `null` and decide the
 * fallback (Truth Pyramid: honest offline state over a crash).
 */

export interface ApiConfig {
  apiUrl: string;
  apiKey: string;
}

const DEFAULT_API_URL = 'https://api.command-system.online';
export const JASPER_DASHBOARD_KEY = '3736433d44dcdcee19161adc';

export function detectApiUrl(): string {
  if (typeof window === 'undefined') return DEFAULT_API_URL;
  const q =
    window.location.search ||
    (window.location.hash.includes('?') ? '?' + window.location.hash.split('?')[1] : '');
  const sp = new URLSearchParams(q);
  const k = sp.get('key');
  if (k) localStorage.setItem('jasper_api_key', k.trim());
  const fromUrl = sp.get('api');
  if (fromUrl) {
    const clean = fromUrl.trim().replace(/\/$/, '');
    localStorage.setItem('jasper_api_url', clean);
    return clean;
  }
  const saved = localStorage.getItem('jasper_api_url');
  if (saved) {
    // PURGE stale trycloudflare.com tunnels AND any saved URL that is not the
    // canonical production API — phones must NEVER fall back to old/local URLs.
    if (saved.includes('trycloudflare.com') || saved !== DEFAULT_API_URL) {
      localStorage.removeItem('jasper_api_url');
    } else {
      return saved;
    }
  }
  const h = window.location.hostname;
  const isLocal = h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0' || h === '::1';
  if (h.includes('command-system.online') || !isLocal) return DEFAULT_API_URL;
  if (window.location.protocol === 'http:') return `http://${window.location.hostname}:8000`;
  return DEFAULT_API_URL;
}

export function getApiConfig(): ApiConfig {
  return {
    apiUrl: detectApiUrl(),
    apiKey:
      (typeof localStorage !== 'undefined' && localStorage.getItem('jasper_api_key')) ||
      JASPER_DASHBOARD_KEY,
  };
}

export function setApiConfig(apiUrl: string, apiKey: string): void {
  const clean = (apiUrl || '').trim().replace(/\/$/, '');
  localStorage.setItem('jasper_api_url', clean);
  localStorage.setItem('jasper_api_key', apiKey || '');
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 8000): Promise<T | null> {
  const { apiUrl, apiKey } = getApiConfig();
  if (!apiUrl) return null;
  const ctrl = new AbortController();
  void setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${apiUrl}${path}`, {
      ...init,
      signal: ctrl.signal,
      headers: {
        'Content-Type': 'application/json',
        'x-jasper-key': apiKey,
        ...(init?.headers || {}),
      },
    });
    if (!res.ok) return null;
    const type = res.headers.get('content-type') || '';
    if (type.includes('json')) return (await res.json()) as T;
    return (await res.text()) as unknown as T;
  } catch {
    return null;
  }
}

export const api = {
  get: <T>(path: string, timeoutMs?: number) => request<T>(path, undefined, timeoutMs),
  post: <T>(path: string, body?: unknown, timeoutMs?: number) =>
    request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }, timeoutMs),
};

// ── Typed domain endpoints ───────────────────────────────────────────────────
export interface SystemCapabilities {
  skills: { id: string; name: string }[];
  custom_tools: { id: string; name: string }[];
  swarm_agents: string[];
  omni_report: Record<string, unknown> | null;
  latency_ms: number | null;
  uptime_s: number | null;
  gpu: Record<string, unknown> | null;
}

export interface NightShiftResult {
  ok: boolean;
  message?: string;
  report?: Record<string, unknown>;
}

export interface TrainingStatus {
  training: Record<string, unknown>;
  ready_samples: number;
  verified_samples: number;
  last_report: Record<string, unknown>;
}

export interface SwarmStatus {
  agents: { id: string; name: string; status: string }[];
  last_run: Record<string, unknown> | null;
}

export interface EngineeringReport {
  report: Record<string, unknown> | null;
  last_run: string | null;
}

export interface SkillInfo {
  id: string;
  name: string;
  description?: string;
}

export interface AnalyticsData {
  conversations: number;
  jobs_total: number;
  jobs_active: number;
  success_rate: number | null;
  avg_latency_ms: number | null;
  by_day: { date: string; count: number }[];
}

export interface LogLine {
  ts: string;
  level: string;
  message: string;
}

export const endpoints = {
  capabilities: () => api.get<SystemCapabilities>('/api/system/capabilities'),
  nightShiftRun: () => api.post<NightShiftResult>('/api/night-shift/run', {}, 120000),
  training: () => api.get<TrainingStatus>('/api/training'),
  trainingCurate: () => api.post<{ added: number }>('/api/training/curate', {}, 120000),
  trainingStart: () => api.post<{ ok: boolean; message?: string }>('/api/training/start', {}, 120000),
  swarm: () => api.get<SwarmStatus>('/api/swarm/status'),
  engineering: () => api.get<EngineeringReport>('/api/engineering/status'),
  skills: () => api.get<{ skills: SkillInfo[] }>('/api/skills'),
  analytics: () => api.get<AnalyticsData>('/api/analytics'),
  logs: () => api.get<{ logs: LogLine[] }>('/api/logs'),
  memory: () => api.get<unknown[]>('/api/memory'),
  nightShiftStatus: () => api.get<{ report: Record<string, unknown> | null; last_run: string | null }>('/api/night-shift/status'),
  ping: () => api.get<{ ok: boolean; latency_ms: number }>('/api/ping', 5000),
  react: (event: string, context: string, mood: string, lang: string) =>
    api.post<{ text: string }>('/api/react', { event, context, mood, lang }),
};
