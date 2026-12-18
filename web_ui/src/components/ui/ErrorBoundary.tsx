import { Component } from 'react';
import type { ReactNode } from 'react';
import { AlertTriangle } from 'lucide-react';

/**
 * ErrorBoundary — a class-based React error boundary.
 * Catches render-time exceptions in its subtree and shows a calm
 * "System Recovery Mode" panel instead of a white screen.
 */
export default class ErrorBoundary extends Component<
  { fallback?: ReactNode; children?: ReactNode },
  { err: Error | null }
> {
  constructor(p: { fallback?: ReactNode; children?: ReactNode }) {
    super(p);
    this.state = { err: null };
  }
  static getDerivedStateFromError(err: Error) {
    return { err };
  }
  render() {
    if (this.state.err)
      return this.props.fallback !== undefined ? this.props.fallback : (
        <div className="min-h-screen bg-[#0a0a0a] text-red-400 flex flex-col items-center justify-center p-6 text-center">
          <AlertTriangle className="w-12 h-12 mb-3" />
          <h2 className="text-xl font-bold mb-2">System Recovery Mode</h2>
          <p className="text-sm text-zinc-400 mb-4">{String(this.state.err?.message || 'UI Error')}</p>
          <button onClick={() => window.location.reload()} className="px-4 py-2 border border-red-500/60 bg-red-500/10 rounded text-sm">
            Retry
          </button>
        </div>
      );
    return this.props.children;
  }
}
