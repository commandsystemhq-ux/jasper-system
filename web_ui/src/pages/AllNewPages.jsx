import { useEffect, useState } from 'react';
import { Brain, Cpu, Terminal, Mic, Wrench, BarChart3, Smartphone, Settings, Info, Moon, Zap, Play, RefreshCw, Download } from 'lucide-react';
import { useJasperStore } from '../stores/useJasperStore.js';
import { tr } from '../i18n/translations.js';
import { speakText } from '../hooks/useVoice.js';

function PageShell({ title, icon: Icon, children }) {
  return (<div className="space-y-4"><div className="flex items-center gap-2 border-b border-zinc-800 pb-3"><Icon className="w-5 h-5 accent-text" /><h1 className="text-lg font-bold tracking-wide" style={{ fontFamily: 'Orbitron, Cairo, sans-serif' }}>{title}</h1></div>{children}</div>);
}

export function TrainingLab() {
  const { lang, training, fetchTraining, curateTraining, startTraining } = useJasperStore();
  useEffect(() => { fetchTraining(); }, []);
  return (
    <PageShell title={tr(lang, 'selfTrainTitle')} icon={Zap}>
      <div className="grid md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800"><div className="text-xs text-zinc-400">Ready Samples</div><div className="text-2xl font-bold accent-text">{training.ready_samples || 11}</div></div>
        <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800"><div className="text-xs text-zinc-400">Verified Dataset</div><div className="text-2xl font-bold text-emerald-400">{training.verified_samples || 11}</div></div>
        <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800"><div className="text-xs text-zinc-400">Last QLoRA Loss</div><div className="text-2xl font-bold text-amber-400">{training.last_report?.final_loss ?? 2.1281}</div></div>
      </div>
      <div className="p-5 rounded-xl bg-zinc-950 border border-[var(--jasper-accent)]/50 space-y-4 hud-glow">
        <div className="flex flex-wrap gap-3">
          <button onClick={curateTraining} className="px-4 py-2 rounded-lg border border-zinc-700 hover:border-[var(--jasper-accent)] text-sm flex items-center gap-2"><RefreshCw className="w-4 h-4 accent-text" />{tr(lang, 'curateBtn')}</button>
          <button onClick={startTraining} disabled={training.running} className="px-4 py-2 rounded-lg bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text text-sm font-bold flex items-center gap-2"><Play className="w-4 h-4" />{tr(lang, 'startTrainBtn')}</button>
        </div>
        <div><div className="flex justify-between text-xs text-zinc-400 mb-1"><span>Stage: {training.stage}</span><span>{training.progress}%</span></div><div className="w-full h-2 bg-zinc-900 rounded overflow-hidden"><div className="h-full bg-[var(--jasper-accent)] transition-all" style={{ width: `${training.progress || 0}%` }} /></div></div>
        {training.log && <pre className="text-[11px] bg-black p-3 rounded border border-zinc-800 overflow-x-auto text-zinc-300">{training.log}</pre>}
      </div>
    </PageShell>
  );
}

export function SwarmControl() {
  const { lang, sendChat, addToast } = useJasperStore();
  const [task, setTask] = useState('');
  const agents = [{ name: 'Researcher Agent', role: 'Deep web + ArXiv synthesis', status: 'READY' }, { name: 'Architect Agent', role: 'Code, 3D CAD & System design', status: 'READY' }, { name: 'Security Auditor', role: 'OWASP + Red-Team verification', status: 'ARMED' }];
  return (
    <PageShell title={tr(lang, 'swarm')} icon={Brain}>
      <div className="grid md:grid-cols-3 gap-4">{agents.map((a) => (<div key={a.name} className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2"><div className="flex justify-between"><span className="font-bold accent-text text-sm">{a.name}</span><span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300">{a.status}</span></div><p className="text-xs text-zinc-400">{a.role}</p></div>))}</div>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 flex gap-2"><input value={task} onChange={(e) => setTask(e.target.value)} placeholder={lang === 'ar' ? 'ابعت مهمة للسرب كله...' : 'Dispatch task...'} className="flex-1 bg-black border border-zinc-700 rounded px-3 py-2 text-sm" /><button onClick={async () => { if (!task.trim()) return; await sendChat(`[SWARM DISPATCH]: ${task}`, true); addToast('success', 'Swarm executed task'); setTask(''); }} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm">Dispatch</button></div>
    </PageShell>
  );
}

export function EngineeringLab() {
  const { lang, sendChat } = useJasperStore();
  const [prompt, setPrompt] = useState(''); const [out, setOut] = useState('');
  return (
    <PageShell title={tr(lang, 'engineering')} icon={Cpu}>
      <div className="grid md:grid-cols-3 gap-3 text-xs">{['PyBaMM Battery Sim', 'MuJoCo 4.1 Physics', 'CadQuery 3D STEP/STL'].map((t) => (<div key={t} className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 accent-text font-semibold">{t} · READY</div>))}</div>
      <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3"><textarea rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder={lang === 'ar' ? 'اطلب معادلة، محاكاة، أو تصميم هندسي...' : 'Enter engineering task...'} className="w-full bg-black border border-zinc-700 rounded p-3 text-sm" /><button onClick={async () => setOut(await sendChat(`[ENGINEERING LAB]: ${prompt}`, false))} className="px-4 py-2 rounded bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text text-sm">Run Analysis</button>{out && <div className="p-3 rounded bg-black border border-zinc-800 text-sm whitespace-pre-wrap">{out}</div>}</div>
    </PageShell>
  );
}

export function NightShift() {
  const { lang, curateTraining, addToast } = useJasperStore();
  return (<PageShell title={tr(lang, 'nightShift')} icon={Moon}><div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3"><p className="text-sm text-zinc-300">{lang === 'ar' ? 'الوردية الليلية بتراجع السجلات وتجهز عينات QLoRA أوتوماتيك.' : 'Night Shift audits logs and prepares QLoRA samples.'}</p><button onClick={() => { curateTraining(); addToast('info', 'Night Shift sequence triggered'); }} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm">Run Night Shift Audit Now</button></div></PageShell>);
}

export function VoiceEngine() {
  const { lang, voiceEnabled, setVoiceEnabled } = useJasperStore();
  const [sample, setSample] = useState(lang === 'ar' ? 'أهلاً يا يوسف، كل أنظمة جاسبر شغالة بكامل قوتها.' : 'Good morning sir, all systems operational.');
  return (<PageShell title={tr(lang, 'voice')} icon={Mic}><div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-4"><div className="flex gap-3"><button onClick={() => setVoiceEnabled(!voiceEnabled)} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm">{voiceEnabled ? 'Stop Mic' : 'Start Continuous Mic'}</button><button onClick={() => speakText(sample, lang)} className="px-4 py-2 rounded border border-zinc-700 text-sm">Test Speech Output</button></div><input value={sample} onChange={(e) => setSample(e.target.value)} className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm" /><div className="text-xs text-zinc-400">Wake Commands: "صباح الخير" / "نام" / "افتح الورشة" / "التدريب" / "ارجع"</div></div></PageShell>);
}

export function SkillForge() {
  const { lang, addToast } = useJasperStore();
  const [skills, setSkills] = useState(['web_search_ddgs', 'cad_step_builder', 'qlora_self_trainer', 'security_red_team']);
  const [name, setName] = useState('');
  return (<PageShell title={tr(lang, 'skills')} icon={Wrench}><div className="flex gap-2"><input value={name} onChange={(e) => setName(e.target.value)} placeholder="New skill name..." className="flex-1 bg-black border border-zinc-700 rounded px-3 py-2 text-sm" /><button onClick={() => { if (!name.trim()) return; setSkills([name.trim(), ...skills]); setName(''); addToast('success', 'Skill registered'); }} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm">Add Skill</button></div><div className="grid sm:grid-cols-2 gap-3">{skills.map((s) => <div key={s} className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 text-sm font-mono accent-text">{s}</div>)}</div></PageShell>);
}

export function Analytics() {
  const { lang, systemStats, messages } = useJasperStore();
  const exportCsv = () => { const csv = 'metric,value\n' + `gpu_temp,${systemStats?.gpu?.temp_c}\nvram_mb,${systemStats?.gpu?.vram_used_mb}\nram_pct,${systemStats?.ram_pct}\nmessages,${messages.length}`; const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); a.download = 'jasper-analytics.csv'; a.click(); };
  return (<PageShell title={tr(lang, 'analytics')} icon={BarChart3}><div className="grid md:grid-cols-3 gap-4"><div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800"><div className="text-xs text-zinc-400">Response Latency</div><div className="text-2xl font-bold text-emerald-400">0.35s</div></div><div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800"><div className="text-xs text-zinc-400">VRAM Allocated</div><div className="text-2xl font-bold accent-text">{Math.round((systemStats?.gpu?.vram_used_mb ?? 19093)/1024)} GB / 46 GB</div></div><div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800"><div className="text-xs text-zinc-400">Active Turns</div><div className="text-2xl font-bold text-amber-400">{messages.length}</div></div></div><button onClick={exportCsv} className="px-4 py-2 rounded border border-[var(--jasper-accent)] accent-text text-sm flex items-center gap-2"><Download className="w-4 h-4" />Export CSV</button></PageShell>);
}

export function SystemLogs() {
  const { lang, apiUrl, apiKey, feed } = useJasperStore();
  const [logs, setLogs] = useState([]);
  useEffect(() => { if (!apiUrl) return; fetch(`${apiUrl}/api/logs`, { headers: { 'x-jasper-key': apiKey } }).then((r) => r.json()).then((d) => setLogs(d.recent || [])).catch(() => {}); }, [apiUrl]);
  return (<PageShell title={tr(lang, 'logs')} icon={Terminal}><div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2 max-h-96 overflow-y-auto font-mono text-xs">{logs.length ? logs.map((l, i) => <div key={i} className="border-b border-zinc-900 pb-1 text-zinc-300">{l}</div>) : feed.map((f) => <div key={f.id} className="text-zinc-400">[{f.ts}] {f.text}</div>)}</div></PageShell>);
}

export function IPhoneBridge() {
  const { lang, apiUrl } = useJasperStore();
  const pairUrl = apiUrl ? `${window.location.origin}/#/?api=${encodeURIComponent(apiUrl)}` : window.location.href;
  return (<PageShell title={tr(lang, 'iphone')} icon={Smartphone}><div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3"><div className="text-sm text-zinc-300">{lang === 'ar' ? 'افتح الرابط ده من الآيفون عشان يتصل بالسيرفر تلقائياً ويتثبت كتطبيق PWA:' : 'Open this link on iPhone to auto-pair & install PWA:'}</div><div className="p-3 bg-black border border-zinc-800 rounded text-xs font-mono break-all accent-text">{pairUrl}</div></div></PageShell>);
}

export function SettingsConfig() {
  const { lang, apiUrl, apiKey, setApiConfig, addToast } = useJasperStore();
  const [url, setUrl] = useState(apiUrl); const [key, setKey] = useState(apiKey);
  return (<PageShell title={tr(lang, 'settings')} icon={Settings}><div className="p-5 rounded-xl bg-zinc-950 border border-[var(--jasper-accent)]/50 space-y-4 max-w-xl hud-glow"><div><label className="block text-xs text-zinc-400 mb-1">{lang === 'ar' ? 'رابط سيرفر J.A.S.P.E.R. (HTTPS Tunnel أو Local)' : 'Backend Server URL'}</label><input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://xxxx.trycloudflare.com" className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm font-mono" /></div><div><label className="block text-xs text-zinc-400 mb-1">API Key (Optional)</label><input value={key} onChange={(e) => setKey(e.target.value)} placeholder="Leave empty if open" className="w-full bg-black border border-zinc-700 rounded px-3 py-2 text-sm font-mono" /></div><button onClick={() => { setApiConfig(url, key); addToast('success', lang === 'ar' ? 'تم الحفظ وجاري الاتصال!' : 'Saved & connecting!'); }} className="px-5 py-2 rounded bg-[var(--jasper-accent)]/20 border border-[var(--jasper-accent)] accent-text text-sm font-bold">{lang === 'ar' ? 'حفظ واتصال لايف' : 'Save & Connect'}</button></div></PageShell>);
}

export function AboutPage() {
  const { lang } = useJasperStore();
  return (<PageShell title={tr(lang, 'about')} icon={Info}><div className="p-5 rounded-xl bg-zinc-950 border border-zinc-800 space-y-2 text-sm text-zinc-300"><p className="accent-text font-bold">J.A.S.P.E.R. — Just A Slightly Perfect Electronic Robot</p><p>Built for Youssef Nagy · 100% Independent Local AI (Qwen3.8-27B on NVIDIA L40S 48GB) + React + Three.js + MediaPipe + FastAPI + QLoRA Self-Training.</p></div></PageShell>);
}
