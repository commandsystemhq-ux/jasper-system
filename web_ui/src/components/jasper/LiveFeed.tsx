import { useJasperStore } from '../../stores/useJasperStore';

/**
 * LiveFeed — Gate 2.6: the holographic activity stream.
 *
 * Renders up to 5 items from useJasperStore((s) => s.feed) as a sleek
 * Pure Void overlay in the top-right corner. Every entry carries a stable
 * numeric key (item.id) so React reconciles by identity — removals are
 * pure state filters, never DOM removeChild calls (zero crashes).
 * The .feed-item-in CSS animation (transform/opacity only) slides each
 * new entry in; the store auto-dismisses each item after 10 s.
 */
const KIND_LABEL: Record<string, string> = {
  chat: 'CHAT',
  tool: 'TOOL',
  plan: 'PLAN',
  system: 'SYS',
  guardian: 'GUARD',
  offline: 'OFFLINE',
};

export default function LiveFeed() {
  const feed = useJasperStore((s) => s.feed);
  if (feed.length === 0) return null;

  return (
    <div
      className="pointer-events-none fixed top-16 right-3 z-40 flex w-72 max-w-[calc(100vw-24px)] flex-col gap-1.5"
      aria-live="polite"
      aria-label="Live activity feed"
    >
      {feed.map((item) => (
        <div
          key={item.id}
          className="feed-item-in pointer-events-auto flex items-start gap-2 border border-[var(--jasper-accent)]/25 bg-black/70 px-2.5 py-1.5 backdrop-blur-sm"
          style={{ boxShadow: '0 0 12px rgba(0, 217, 255, 0.12), inset 0 0 8px rgba(0, 217, 255, 0.05)' }}
        >
          <span
            className="mt-0.5 shrink-0 font-mono text-[8px] uppercase tracking-[0.2em] text-[var(--jasper-accent)]/80"
            dir="ltr"
          >
            {KIND_LABEL[item.kind] || item.kind.toUpperCase()}
          </span>
          <span className="min-w-0 flex-1 truncate font-mono text-[10px] text-zinc-300" title={item.text}>
            {item.text}
          </span>
          <span className="shrink-0 font-mono text-[8px] text-zinc-600" dir="ltr">
            {item.ts}
          </span>
        </div>
      ))}
    </div>
  );
}