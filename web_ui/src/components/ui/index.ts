/**
 * components/ui — clean barrel for the shared UI primitives.
 *
 * Every overlay / chrome component lives in its OWN file (one component per
 * file) and is re-exported here so App.tsx / CommandCenter.tsx can import
 * from a single, stable path: `../components/ui`.
 */
export { default as ErrorBoundary } from './ErrorBoundary';
export { default as ToastContainer } from './ToastContainer';
export { default as MomentOverlay } from './MomentOverlay';
export { default as RoutineModal } from './RoutineModal';
export { default as CommandPalette } from './CommandPalette';
export { default as GestureOverlay } from './GestureOverlay';
export { default as JarvisWakeSequence } from './JarvisWakeSequence';
export { default as DeepSleepScene } from './DeepSleepScene';
export { default as WakeBloom } from './WakeBloom';
export { default as TypewriterLine } from './TypewriterLine';
export { default as LoadingScreen } from './LoadingScreen';
export { default as ProtectedRoute } from './ProtectedRoute';
