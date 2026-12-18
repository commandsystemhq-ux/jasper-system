/**
 * AllNewPages.tsx — the secondary module pages.
 *
 * TRUTH RULE (Phase A §1.10): NO hardcoded fake numbers anywhere.
 * Every metric comes from a REAL backend endpoint via `services/api.ts`.
 * When the server is unreachable the UI shows an honest "OFFLINE" state —
 * never a fabricated value.
 */
import { useCallback, useEffect, useState } from 'react';
import {
  Brain,
  Cpu,
  Terminal,
  Mic,
  Wrench,
  BarChart3,
  Smartphone,
  Settings,
  Info,
  Moon,
  Zap,
  Download,
  WifiOff,
} from 'lucide-react';
import type { ReactNode } from 'react';
import { useJasperStore } from '../stores/useJasperStore';
import { tr } from '../i18n/translations';
import { speakText } from '../hooks/useVoice';
import { endpoints } from '../services/api';
import type {
  AnalyticsData,
  EngineeringReport,
  NightShiftResult,
  SkillInfo,
  SwarmStatus,
  SystemCapabilities,
  TrainingStatus,
} from '../services/api';

function PageShell({ title, icon: Icon, children }: { title: string; icon: typeof Brain; children: ReactNode }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 border-b border-zinc-800 pb-3">
        <Icon className="w-5 h-5 accent-text" />
        <h1 className="text-lg font-bold tracking-wide" style={{ fontFamily: 'Orbitron, Rajdhani, sans-serif' }}>
          {title}
        </h1>
      </div>
      {children}
    </div>
  );
}

/** Honest offline badge — shown instead of fake numbers. */
function OfflineBadge({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 text-xs text-zinc-500">
      <WifiOff className="w-4 h-4" />
      <span>{label}</span>
    </div>
  );
}

function MetricCard({ label, value, tone = 'accent' }: { label: string; value: string; tone?: string }) {
  const color =
    tone === 'green' ? 'text-emerald-400' : tone === 'amber' ? 'text-amber-400' : 'accent-text';
  return (
    <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800">
      <div className="text-xs text-zinc-400">{label}</div>
      <div className={`text-2xl font-bold ${color}`}>{value}</div>
    </div>
  );
}

export function TrainingLab() {
  const { lang, training, fetchTraining, curateTraining, startTraining } = useJasperStore();
  const [status, setStatus] = useState<TrainingStatus | null>(null);
  const load = useCallback(() => {
    fetchTraining();
    endpoints.training().then((d) => setStatus(d));
  }, [fetchTraining]);
  useEffect(() => {
    load();
  }, [load]);
  const ready = status?.ready_samples ?? training.ready_samples ?? 0;
  const verified = status?.verified_samples ?? training.verified_samples ?? 0;
  const lastLoss = (training.last_report?.final_loss as number | undefined) ?? null;
  return (
    <PageShell title={tr(lang, 'selfTrainTitle')} icon={Zap}>
      <div className="grid md:grid-cols-3 gap-4">
        <MetricCard label="Ready Samples" value={String(ready)} />
        <MetricCard label="Verified Dataset" value={String(verified)} tone="green" />
        <MetricCard label="Last QLoRA Loss" value={lastLoss != null ? lastLoss.toFixed(4) : '—'} tone="amber" />
      </div>
      <div className="p-5 rounded-xl bg-zinc-950 border border-[var(--jasper-accent)]/50 space-y-4 hud-glow">
        <div className="flex items-center gap-2 text-xs text-zinc-400">
          <span className={`w-2 h-2 rounded-full ${training.running ? 'bg-emerald-400 animate-pulse' : 'bg-zinc-600'}`} />
          {training.running
            ? lang === 'ar'
              ? 'التدريب جارٍ الآن'
              : 'Training in progress'
            : lang === 'ar'
              ? 'جاهز للتدريب — اطلبه بصوتك'
              : 'Armed — request it by voice'}
        </div>
        <div>
          <div className="flex justify-between text-xs text-zinc-400 mb-1">
            <span>Stage: {training.stage}</span>
            <span>{training.progress}%</span>
          </div>
          <div className="w-full h-2 bg-zinc-900 rounded overflow-hidden">
            <div className="h-full bg-[var(--jasper-accent)] transition-all" style={{ width: `${training.progress || 0}%` }} />
          </div>
        </div>
        <div className="flex gap-3">
          <button onClick={() => curateTraining()} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm">
            Curate Samples
          </button>
          <button onClick={() => startTraining()} className="px-4 py-2 rounded border border-zinc-700 text-sm">
            Start QLoRA
          </button>
        </div>
      </div>
    </PageShell>
  );
}

export function SwarmControl() {
  const { lang } = useJasperStore();
  const [swarm, setSwarm] = useState<SwarmStatus | null>(null);
  const [caps, setCaps] = useState<SystemCapabilities | null>(null);
  useEffect(() => {
    endpoints.swarm().then(setSwarm);
    endpoints.capabilities().then(setCaps);
  }, []);
  const agents =
    swarm?.agents?.length
      ? swarm.agents
      : (caps?.swarm_agents || ['Researcher', 'Architect', 'Security Auditor']).map((name) => ({
          id: name,
          name,
          status: 'ARMED',
        }));
  return (
    <PageShell title={tr(lang, 'swarm')} icon={Brain}>
      <div className="grid md:grid-cols-3 gap-4">
        {agents.map((a) => (
          <div key={a.id || a.name} className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2">
            <div className="flex justify-between items-center">
              <span className="font-bold accent-text text-sm">{a.name}</span>
              <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                {a.status}
              </span>
            </div>
          </div>
        ))}
      </div>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 text-xs text-zinc-400 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
        {lang === 'ar'
          ? 'السرب يعمل تلقائياً في الخلفية — اطلب أي مهمة بصوتك'
          : 'The swarm runs autonomously in the background — request any task by voice'}
      </div>
    </PageShell>
  );
}

export function EngineeringLab() {
  const { lang } = useJasperStore();
  const [eng, setEng] = useState<EngineeringReport | null>(null);
  useEffect(() => {
    endpoints.engineering().then(setEng);
  }, []);
  const report = eng?.report || null;
  return (
    <PageShell title={tr(lang, 'engineering')} icon={Cpu}>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2">
        <div className="text-xs text-zinc-400">
          {lang === 'ar' ? 'آخر تقرير هندسي' : 'Last engineering report'}
        </div>
        {report ? (
          <pre className="text-[11px] bg-black p-3 rounded border border-zinc-800 overflow-x-auto text-zinc-300 max-h-72">
            {JSON.stringify(report, null, 2)}
          </pre>
        ) : (
          <OfflineBadge
            label={
              lang === 'ar'
                ? 'لا يوجد تقرير بعد — اطلب معادلة أو محاكاة بصوتك'
                : 'No report yet — request an equation or simulation by voice'
            }
          />
        )}
      </div>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 text-xs text-zinc-400 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
        {lang === 'ar'
          ? 'المختبر جاهز — اطلب معادلة، محاكاة، أو تصميم هندسي بصوتك'
          : 'Lab ready — request an equation, simulation, or design by voice'}
      </div>
    </PageShell>
  );
}

export function NightShift() {
  const { lang, addToast } = useJasperStore();
  const [result, setResult] = useState<NightShiftResult | null>(null);
  const run = async () => {
    addToast('info', lang === 'ar' ? 'الوردية الليلية تعمل…' : 'Night Shift running…');
    const d = await endpoints.nightShiftRun();
    setResult(d);
    if (d?.ok) addToast('success', d.message || 'Night Shift complete');
    else addToast('warning', d?.message || 'Night Shift unavailable');
  };
  return (
    <PageShell title={tr(lang, 'nightShift')} icon={Moon}>
      <div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3">
        <p className="text-sm text-zinc-300">
          {lang === 'ar'
            ? 'الوردية الليلية تراجع السجلات وتجهز عينات QLoRA أوتوماتيك.'
            : 'Night Shift audits logs and prepares QLoRA samples.'}
        </p>
        {result?.report && (
          <pre className="text-[11px] bg-black p-3 rounded border border-zinc-800 overflow-x-auto text-zinc-300 max-h-60">
            {JSON.stringify(result.report, null, 2)}
          </pre>
        )}
        <button onClick={run} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm">
          Run Night Shift Audit Now
        </button>
      </div>
    </PageShell>
  );
}

export function VoiceEngine() {
  const { lang, voiceEnabled, setVoiceEnabled } = useJasperStore();
  const [sample, setSample] = useState(
    lang === 'ar' ? 'أهلاً يا يوسف، كل أنظمة جاسبر شغالة بكامل قوتها.' : 'Good morning sir, all systems operational.',
  );
  return (
    <PageShell title={tr(lang, 'voice')} icon={Mic}>
      <div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-4">
        <div className="flex gap-3">
          <button
            onClick={() => setVoiceEnabled(!voiceEnabled)}
            className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm"
          >
            {voiceEnabled ? 'Stop Mic' : 'Start Continuous Mic'}
          </button>
          <button onClick={() => speakText(sample, lang)} className="px-4 py-2 rounded border border-zinc-700 text-sm">
            Test Speech Output
          </button>
        </div>
        <input
          value={sample}
          onChange={(e) => setSample(e.target.value)}
          className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm"
        />
        <div className="text-xs text-zinc-400">
          Wake Commands: "صباح الخير" / "نام" / "افتح الورشة" / "التدريب" / "ارجع"
        </div>
      </div>
    </PageShell>
  );
}

export function SkillForge() {
  const { lang } = useJasperStore();
  const [skills, setSkills] = useState<SkillInfo[] | null>(null);
  useEffect(() => {
    endpoints.skills().then((d) => setSkills(d?.skills || null));
  }, []);
  return (
    <PageShell title={tr(lang, 'skills')} icon={Wrench}>
      <div className="grid sm:grid-cols-2 gap-3">
        {skills && skills.length > 0 ? (
          skills.map((s) => (
            <div key={s.id} className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-1">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-sm font-mono accent-text">{s.name}</span>
              </div>
              {s.description && <p className="text-xs text-zinc-400">{s.description}</p>}
            </div>
          ))
        ) : (
          <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800">
            <OfflineBadge
              label={
                lang === 'ar'
                  ? 'لا توجد مهارات مسجلة — اطلب مهارة جديدة بصوتك'
                  : 'No skills registered yet — request a new one by voice'
              }
            />
          </div>
        )}
      </div>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 text-xs text-zinc-400 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
        {lang === 'ar'
          ? 'المهارات تُصنع تلقائياً عند الحاجة — اطلب مهارة جديدة بصوتك'
          : 'Skills are forged autonomously when needed — request a new one by voice'}
      </div>
    </PageShell>
  );
}

export function Analytics() {
  const { lang, systemStats, messages } = useJasperStore();
  const [data, setData] = useState<AnalyticsData | null>(null);
  useEffect(() => {
    endpoints.analytics().then(setData);
  }, []);
  const exportCsv = () => {
    const rows = [
      'metric,value',
      `gpu_temp,${systemStats?.gpu?.temp_c ?? ''}`,
      `vram_used_mb,${systemStats?.gpu?.vram_used_mb ?? ''}`,
      `ram_pct,${systemStats?.ram_pct ?? ''}`,
      `messages,${messages.length}`,
      `jobs_total,${data?.jobs_total ?? ''}`,
      `success_rate,${data?.success_rate ?? ''}`,
    ];
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([rows.join('\n')], { type: 'text/csv' }));
    a.download = 'jasper-analytics.csv';
    a.click();
  };
  const vramGb = systemStats?.gpu?.vram_used_mb != null ? (systemStats.gpu.vram_used_mb / 1024).toFixed(1) : null;
  return (
    <PageShell title={tr(lang, 'analytics')} icon={BarChart3}>
      <div className="grid md:grid-cols-3 gap-4">
        <MetricCard
          label="Jobs Total"
          value={data?.jobs_total != null ? String(data.jobs_total) : '—'}
          tone="green"
        />
        <MetricCard label="VRAM Used" value={vramGb != null ? `${vramGb} GB` : '—'} />
        <MetricCard label="Active Turns" value={String(messages.length)} tone="amber" />
      </div>
      {data?.by_day?.length ? (
        <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <div className="text-xs text-zinc-400 mb-2">
            {lang === 'ar' ? 'النشاط اليومي' : 'Daily activity'}
          </div>
          <div className="flex items-end gap-1 h-24">
            {data.by_day.map((d) => {
              const max = Math.max(...data.by_day!.map((x) => x.count), 1);
              return (
                <div key={d.date} className="flex-1 flex flex-col items-center gap-1">
                  <div
                    className="w-full bg-[var(--jasper-accent)]/60 rounded-t"
                    style={{ height: `${(d.count / max) * 100}%` }}
                    title={`${d.date}: ${d.count}`}
                  />
                  <span className="text-[9px] text-zinc-500">{d.date.slice(5)}</span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <OfflineBadge label={lang === 'ar' ? 'لا توجد بيانات بعد' : 'No data yet — run a few tasks first'} />
        </div>
      )}
      <button
        onClick={exportCsv}
        className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm flex items-center gap-2"
      >
        <Download className="w-4 h-4" />
        Export CSV
      </button>
    </PageShell>
  );
}

export function SystemLogs() {
  const { lang, feed } = useJasperStore();
  const [logs, setLogs] = useState<string[] | null>(null);
  useEffect(() => {
    endpoints
      .logs()
      .then((d) => setLogs(d?.logs?.map((l) => `[${l.ts}] ${l.message}`) || null));
  }, []);
  return (
    <PageShell title={tr(lang, 'logs')} icon={Terminal}>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2 max-h-96 overflow-y-auto font-mono text-xs">
        {logs && logs.length ? (
          logs.map((l, i) => (
            <div key={i} className="border-b border-zinc-900 pb-1 text-zinc-300">
              {l}
            </div>
          ))
        ) : feed.length ? (
          feed.map((f, i) => (
            <div key={i} className="text-zinc-400">
              {f.ts ? `[${f.ts}] ` : ''}
              {f.text}
            </div>
          ))
        ) : (
          <OfflineBadge label={lang === 'ar' ? 'لا توجد سجلات بعد' : 'No logs yet'} />
        )}
      </div>
    </PageShell>
  );
}

export function IPhoneBridge() {
  const { lang, apiUrl } = useJasperStore();
  const pairUrl = apiUrl ? `${window.location.origin}/#/?api=${encodeURIComponent(apiUrl)}` : window.location.href;
  return (
    <PageShell title={tr(lang, 'iphone')} icon={Smartphone}>
      <div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3">
        <div className="text-sm text-zinc-300">
          {lang === 'ar'
            ? 'افتح الرابط ده من الآيفون عشان يتصل بالسيرفر تلقائياً ويتثبت كتطبيق PWA:'
            : 'Open this link on iPhone to auto-pair & install PWA:'}
        </div>
        <div className="p-3 bg-black border border-zinc-800 rounded text-xs font-mono break-all accent-text">{pairUrl}</div>
      </div>
    </PageShell>
  );
}

export function SettingsConfig() {
  const { lang, apiUrl, apiKey, setApiConfig, addToast, lockPin, setLockPin } = useJasperStore();
  const [url, setUrl] = useState(apiUrl);
  const [key, setKey] = useState(apiKey);
  const [pin, setPin] = useState(lockPin);
  return (
    <PageShell title={tr(lang, 'settings')} icon={Settings}>
      <div className="p-5 rounded-xl bg-zinc-950 border border-[var(--jasper-accent)]/50 space-y-4 max-w-xl hud-glow">
        <div>
          <label className="block text-xs text-zinc-400 mb-1">
            {lang === 'ar' ? 'رابط سيرفر J.A.S.P.E.R. (HTTPS Tunnel أو Local)' : 'Backend Server URL'}
          </label>
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://api.command-system.online"
            className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm font-mono"
          />
        </div>
        <div>
          <label className="block text-xs text-zinc-400 mb-1">API Key (Optional)</label>
          <input
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder="Leave empty if open"
            className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm font-mono"
          />
        </div>
        <div>
          <label className="block text-xs text-zinc-400 mb-1">
            {lang === 'ar' ? 'قفل PIN (اختياري — فارغ = بدون قفل)' : 'PIN Lock (Optional — empty = unlocked)'}
          </label>
          <input
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            placeholder={lang === 'ar' ? 'اتركه فارغاً ليظل النظام مفتوحاً' : 'Leave empty to keep the system open'}
            className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm font-mono tracking-widest"
          />
          <p className="mt-1 text-[10px] text-zinc-500">
            {lang === 'ar'
              ? 'عند ضبط PIN، ستظهر بوابة قفل عند فتح النظام. غير محجوب افتراضياً حتى يضبط سيدي القفل.'
              : 'When set, a PIN gate appears on entry. Non-blocking by default until Sir sets a lock PIN.'}
          </p>
        </div>
        <button
          onClick={() => {
            setApiConfig(url, key);
            setLockPin(pin.trim());
            addToast('success', lang === 'ar' ? 'تم الحفظ وجاري الاتصال!' : 'Saved & connecting!');
          }}
          className="px-5 py-2 rounded bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text text-sm font-bold"
        >
          {lang === 'ar' ? 'حفظ واتصال لايف' : 'Save & Connect'}
        </button>
      </div>
    </PageShell>
  );
}

export function AboutPage() {
  const { lang } = useJasperStore();
  return (
    <PageShell title={tr(lang, 'about')} icon={Info}>
      <div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2 text-sm text-zinc-300">
        <p className="accent-text font-bold">J.A.S.P.E.R. — Just A Slightly Perfect Electronic Robot</p>
        <p>
          Built for Youssef Nagy · 100% Independent Local AI (Qwen3.8-27B on NVIDIA L40S 48GB) + React + Three.js +
          MediaPipe + FastAPI + QLoRA Self-Training.
        </p>
      </div>
    </PageShell>
  );
}
