import { motion, AnimatePresence } from 'framer-motion';
import { CheckCircle2, AlertTriangle, Info } from 'lucide-react';
import { useJasperStore } from '../../stores/useJasperStore';

/**
 * ToastContainer — bottom-left stack of transient HUD toasts.
 * Reads the `toasts` array from the store; each toast auto-dismisses
 * (handled by the store) and animates in/out via framer-motion.
 */
export default function ToastContainer() {
  const toasts = useJasperStore((s) => s.toasts);
  const icons = { success: CheckCircle2, error: AlertTriangle, warning: AlertTriangle, info: Info };
  const colors = {
    success: 'border-emerald-400/60 text-emerald-300',
    error: 'border-rose-500/60 text-rose-300',
    warning: 'border-amber-400/60 text-amber-300',
    info: 'border-cyan-400/60 text-cyan-200',
  };
  return (
    <div className="fixed bottom-4 left-4 z-50 flex flex-col gap-2 max-w-xs pointer-events-none">
      <AnimatePresence>
        {toasts.map((t) => {
          const Icon = icons[t.type] || Info;
          return (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, x: -30 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -30 }}
              className={`pointer-events-auto flex items-center gap-2 px-3 py-2 bg-black/90 border backdrop-blur-md rounded text-xs ${colors[t.type] || colors.info}`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{t.text}</span>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
