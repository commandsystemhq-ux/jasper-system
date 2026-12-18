/**
 * MemoryVault.jsx — Timeline of Jasper's memories with filtering and search.
 *
 * STATE MODEL
 *   items   : everything loaded from memoryStore (async, once)
 *   filter  : 'all' | 'success' | 'failure' | 'lesson' | 'idea'
 *   query   : free-text search over title/body/tags
 *   visible : DERIVED with useMemo — never stored as state.
 *             (Derived data in state = two sources of truth = sync bugs.)
 *
 * Cards are grouped by day and drawn along a glowing vertical timeline.
 */
import { useEffect, useMemo, useState } from 'react';
import HudPanel from '../components/jasper/HudPanel';
import { MEMORY_TYPES, loadMemories } from '../lib/memoryStore';
import type { MemoryItem } from '../lib/memoryStore';

function MemoryCard({ item }: { item: MemoryItem }) {
  const t = MEMORY_TYPES[item.type] ?? MEMORY_TYPES.lesson;
  return (
    <article
      className={`relative border ${t.border} ${t.glow} bg-panel/90 p-3 transition hover:-translate-y-0.5 hover:bg-panel`}
    >
      {/* timeline node */}
      <span
        className={`absolute -left-[32px] top-4 flex h-4 w-4 items-center justify-center rounded-full border bg-void text-[9px] ${t.border} ${t.text}`}
        aria-hidden="true"
      >
        {t.icon}
      </span>
      <header className="mb-1 flex items-center justify-between gap-2">
        <h4 className={`font-hud text-xs font-semibold tracking-wider ${t.text}`}>{item.title}</h4>
        <span className={`hud-chip ${t.border} ${t.text}`}>{t.label}</span>
      </header>
      <p className="text-xs leading-relaxed text-arc-glow/85">{item.body}</p>
      {item.tags && item.tags.length > 0 && (
        <footer className="mt-2 flex flex-wrap gap-1">
          {item.tags.map((tag: string) => (
            <span key={tag} className="text-[10px] text-arc/60">
              #{tag}
            </span>
          ))}
        </footer>
      )}
    </article>
  );
}

export default function MemoryVault() {
  const [state, setState] = useState<{ status: 'loading' | 'ready'; source: 'live' | 'sample' | null; items: MemoryItem[] }>({ status: 'loading', source: null, items: [] });

  useEffect(() => {
    let cancelled = false; // guards against setState after unmount
    loadMemories().then(({ source, items }) => {
      if (!cancelled) setState({ status: 'ready', source, items });
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const grouped = useMemo(() => {
    // Group by date, preserving the newest-first order of `items`.
    const map = new Map<string, MemoryItem[]>();
    state.items.forEach((i) => map.set(i.date, [...(map.get(i.date) ?? []), i]));
    return [...map.entries()];
  }, [state.items]);

  return (
    <div className="mx-auto flex h-full max-w-5xl flex-col gap-3 p-4">
      <HudPanel
        title="Memory Vault"
        right={
          <span
            className={`hud-chip ${state.source === 'live' ? 'border-ok/60 text-ok' : 'border-warn/60 text-warn'}`}
            title={state.source === 'live' ? 'Connected to Jasper backend' : 'Backend offline — showing bundled sample data'}
          >
            {state.source === 'live' ? '● LIVE' : '◌ SAMPLE DATA'}
          </span>
        }
      >
        <p className="text-xs text-arc/70">
          {state.items.length} memories · stored autonomously in ChromaDB
        </p>
      </HudPanel>

      <div className="min-h-0 flex-1 overflow-auto pb-6 pl-8 pr-1">
        {state.status === 'loading' && <p className="animate-pulse text-xs text-arc/70">Decrypting vault…</p>}
        {state.status === 'ready' && grouped.length === 0 && (
          <p className="text-xs text-arc/60">No memories yet.</p>
        )}

        {/* the timeline rail */}
        <div className="relative border-l border-arc/40 pl-0">
          {grouped.map(([date, items]) => (
            <section key={date} className="mb-6 pl-6">
              <h3 className="relative mb-3 font-hud text-[11px] tracking-[0.3em] text-arc text-glow">
                <span className="absolute -left-[28px] top-1 h-2 w-2 rotate-45 bg-arc shadow-arc-sm" aria-hidden="true" />
                {date}
              </h3>
              <div className="space-y-3">
                {items.map((i: MemoryItem) => (
                  <MemoryCard key={i.id} item={i} />
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
