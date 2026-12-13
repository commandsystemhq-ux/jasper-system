import { useEffect, useRef, useState, useCallback } from 'react';
import { useJasperStore } from '../stores/useJasperStore.js';

/**
 * useHandGestures — Enhanced with Air Cursor (Holographic Hand Pointer)
 * 
 * FEATURES:
 *  - Real-time hand tracking via MediaPipe Hands
 *  - Holographic cursor that follows the index finger on screen
 *  - PINCH (thumb + index) = CLICK at cursor position
 *  - FIST = Emergency Sleep
 *  - SWIPE L/R = Navigation
 *  - SPREAD = Zoom/Scale gesture
 *  - Visual feedback: glow ring, trail particles, click ripple
 */
export function useHandGestures(onGesture) {
  const { gestureEnabled, setGestureEnabled, addToast, lang } = useJasperStore();
  const [landmarks, setLandmarks] = useState(null);
  const [gestureLabel, setGestureLabel] = useState('');
  const [cursorPos, setCursorPos] = useState({ x: -100, y: -100 });
  const [isPinned, setIsPinned] = useState(false);
  const [clickRipple, setClickRipple] = useState(null);

  const lastSwipeX = useRef(null);
  const lastTrigger = useRef(0);
  const cursorRef = useRef(null);
  const trailRef = useRef([]);

  // ─── Air Cursor: dispatch click at screen position ──────────────────────
  const dispatchClick = useCallback((x, y) => {
    const sx = x * window.innerWidth;
    const sy = y * window.innerHeight;
    // Create ripple effect
    setClickRipple({ x: sx, y: sy, id: Date.now() });
    setTimeout(() => setClickRipple(null), 600);

    // Find the element under the cursor and dispatch a real click
    const el = document.elementFromPoint(sx, sy);
    if (el) {
      el.dispatchEvent(new MouseEvent('click', {
        bubbles: true, cancelable: true, view: window,
        clientX: sx, clientY: sy,
      }));
    }
  }, []);

  useEffect(() => {
    if (!gestureEnabled) {
      setLandmarks(null); setGestureLabel(''); setCursorPos({ x: -100, y: -100 });
      setIsPinned(false);
      return;
    }
    if (window.innerWidth < 768) {
      addToast('info', lang === 'ar' ? 'الإيماءات معطلة على الموبايل' : 'Gestures off on mobile');
      setGestureEnabled(false);
      return;
    }

    let active = true, stream = null, rafId = null;

    async function init() {
      try {
        if (!window.Hands) {
          await new Promise((res, rej) => {
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js';
            s.onload = res; s.onerror = rej;
            document.head.appendChild(s);
          });
        }
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
        const vid = document.createElement('video');
        vid.srcObject = stream; vid.playsInline = true;
        await vid.play();

        const hands = new window.Hands({
          locateFile: (f) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${f}`,
        });
        hands.setOptions({
          maxNumHands: 1,
          modelComplexity: 0,
          minDetectionConfidence: 0.65,
          minTrackingConfidence: 0.6,
        });

        hands.onResults((res) => {
          if (!active) return;
          const lm = res.multiHandLandmarks?.[0];
          if (!lm) {
            setLandmarks(null); setGestureLabel('NO_HAND');
            setCursorPos({ x: -100, y: -100 });
            setIsPinned(false);
            return;
          }
          setLandmarks(lm);

          const thumb = lm[4], idx = lm[8], mid = lm[12], wrist = lm[0];
          const pinch = Math.hypot(thumb.x - idx.x, thumb.y - idx.y);
          const open = Math.hypot(idx.y - wrist.y, mid.y - wrist.y);
          const now = Date.now();
          let g = 'TRACK';

          // ─── AIR CURSOR: mirror X (camera is mirrored) ─────────────────
          const cursorX = 1 - idx.x;  // mirror
          const cursorY = idx.y;
          setCursorPos({ x: cursorX, y: cursorY });

          // Trail for holographic effect
          trailRef.current.push({ x: cursorX, y: cursorY, t: now });
          if (trailRef.current.length > 12) trailRef.current.shift();

          // ─── GESTURE DETECTION ─────────────────────────────────────────
          if (pinch < 0.055) {
            g = 'PINCH';
            setIsPinned(true);
            if (now - lastTrigger.current > 250) {
              lastTrigger.current = now;
              dispatchClick(cursorX, cursorY);
              onGesture?.({ type: 'pinch', x: cursorX, y: cursorY });
            }
          } else {
            setIsPinned(false);
            if (open < 0.22) {
              g = 'FIST';
              if (now - lastTrigger.current > 1200) {
                lastTrigger.current = now;
                onGesture?.({ type: 'fist' });
              }
            } else if (pinch > 0.24) {
              g = 'SPREAD';
              onGesture?.({ type: 'spread', dist: pinch });
            }
          }

          // Swipe detection
          if (lastSwipeX.current !== null && now - lastTrigger.current > 1000) {
            const dx = idx.x - lastSwipeX.current;
            if (Math.abs(dx) > 0.16) {
              g = dx > 0 ? 'SWIPE_L' : 'SWIPE_R';
              lastTrigger.current = now;
              onGesture?.({ type: g.toLowerCase() });
            }
          }
          lastSwipeX.current = idx.x;
          setGestureLabel(g);
        });

        const loop = async () => {
          if (!active) return;
          if (vid.readyState >= 2) {
            try { await hands.send({ image: vid }); } catch {}
          }
          rafId = requestAnimationFrame(loop);
        };
        loop();
      } catch {
        addToast('warning', 'Camera unavailable');
        setGestureEnabled(false);
      }
    }

    init();
    return () => {
      active = false;
      if (rafId) cancelAnimationFrame(rafId);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [gestureEnabled]);

  return { landmarks, gestureLabel, cursorPos, isPinned, clickRipple, trail: trailRef.current };
}

/**
 * AirCursor — The holographic hand cursor overlay component.
 * Renders a glowing ring + trail that follows the tracked hand.
 */
export function AirCursor({ cursorPos, isPinned, clickRipple, trail }) {
  if (cursorPos.x < 0) return null;
  const sx = cursorPos.x * window.innerWidth;
  const sy = cursorPos.y * window.innerHeight;

  return (
    <div className="fixed inset-0 z-[9999] pointer-events-none">
      {/* Trail particles */}
      {trail && trail.map((p, i) => (
        <div
          key={i}
          className="absolute w-2 h-2 rounded-full"
          style={{
            left: p.x * window.innerWidth - 4,
            top: p.y * window.innerHeight - 4,
            background: 'var(--jasper-accent)',
            opacity: (i / trail.length) * 0.4,
            transform: `scale(${0.5 + (i / trail.length) * 0.5})`,
            transition: 'opacity 0.1s',
          }}
        />
      ))}

      {/* Main cursor ring */}
      <div
        className="absolute rounded-full border-2"
        style={{
          left: sx - 20,
          top: sy - 20,
          width: 40,
          height: 40,
          borderColor: isPinned ? '#fff' : 'var(--jasper-accent)',
          boxShadow: isPinned
            ? '0 0 20px var(--jasper-accent), 0 0 40px var(--jasper-glow), inset 0 0 10px var(--jasper-glow)'
            : '0 0 12px var(--jasper-glow)',
          transform: isPinned ? 'scale(0.8)' : 'scale(1)',
          transition: 'transform 0.1s, box-shadow 0.15s',
        }}
      >
        {/* Inner dot */}
        <div
          className="absolute rounded-full"
          style={{
            left: '50%', top: '50%',
            width: 6, height: 6,
            transform: 'translate(-50%, -50%)',
            background: isPinned ? '#fff' : 'var(--jasper-accent)',
            boxShadow: '0 0 8px var(--jasper-accent)',
          }}
        />
      </div>

      {/* Click ripple */}
      {clickRipple && (
        <div
          className="absolute rounded-full border-2 animate-ping"
          style={{
            left: clickRipple.x - 30,
            top: clickRipple.y - 30,
            width: 60,
            height: 60,
            borderColor: 'var(--jasper-accent)',
            opacity: 0.7,
          }}
        />
      )}
    </div>
  );
}
