import { Hand } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';

/**
 * GestureOverlay — a small bottom-right HUD showing live hand landmarks
 * (from the vision pipeline) when gesture control is enabled.
 */
export default function GestureOverlay({ landmarks, label }: { landmarks?: { x: number; y: number }[]; label?: string }) {
  const enabled = useJasperStore((s) => s.gestureEnabled);
  if (!enabled) return null;
  return (
    <div className="fixed bottom-4 right-4 z-40 w-44 h-36 bg-black/85 border border-[var(--jasper-accent)] rounded-lg p-2 backdrop-blur-md">
      <div className="flex items-center justify-between text-[10px] accent-text mb-1">
        <span className="flex items-center gap-1">
          <Hand className="w-3 h-3" /> HAND HUD
        </span>
        <span>{label || 'INIT'}</span>
      </div>
      <svg viewBox="0 0 1 1" className="w-full h-24 bg-zinc-950/80 rounded border border-zinc-800">
        {landmarks ? (
          landmarks.map((pt, i) => <circle key={i} cx={1 - pt.x} cy={pt.y} r="0.024" fill="var(--jasper-accent)" />)
        ) : (
          <text x="0.5" y="0.55" textAnchor="middle" fill="#71717a" fontSize="0.09">
            No Hand
          </text>
        )}
      </svg>
    </div>
  );
}
