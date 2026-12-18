/**
 * ScanlineOverlay.jsx — Full-screen CRT effect (scanlines + vignette + moving beam).
 *
 * `pointer-events-none` is essential: the overlay sits ABOVE everything
 * (z-50) but must never intercept clicks. Mounted ONCE in <App/>.
 */
export default function ScanlineOverlay() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-50 overflow-hidden">
      <div className="scanlines absolute inset-0 opacity-60" />
      <div className="vignette absolute inset-0" />
      <div className="absolute inset-x-0 top-0 h-24 animate-scan bg-gradient-to-b from-transparent via-arc/10 to-transparent" />
    </div>
  );
}
