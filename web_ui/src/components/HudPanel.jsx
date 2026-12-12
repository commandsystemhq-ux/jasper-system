/**
 * HudPanel.jsx — Standard container for every card/section in the UI.
 *
 * Keeping ONE panel component guarantees visual consistency; pages never
 * style their own borders.
 *
 * @param {string} [title]    Small uppercase heading.
 * @param {React.ReactNode} [right] Optional node aligned right of the header.
 * @param {string} [className] Extra utility classes.
 */
export default function HudPanel({ title, right, className = '', children }) {
  return (
    <section className={`hud-panel p-4 ${className}`}>
      {(title || right) && (
        <header className="mb-3 flex items-center justify-between gap-2">
          <h3 className="hud-title">{title}</h3>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}
