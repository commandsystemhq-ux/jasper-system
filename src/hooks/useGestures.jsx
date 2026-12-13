import { useEffect, useRef, useState, useCallback } from 'react';
import { useJasperStore } from '../stores/useJasperStore.js';

/**
 * useHandGestures — Background gesture detection (camera hidden)
 * 
 * FEATURES:
 *  - Real-time hand tracking via MediaPipe Hands (video hidden)
 *  - PINCH (thumb + index) = CLICK at cursor position
 *  - FIST = Emergency Sleep
 *  - SWIPE L/R = Navigation
 *  - SPREAD = Zoom/Scale gesture
 *  - NO visual output — camera is fully hidden
 */
export function useHandGestures(onGesture) {
  const { gestureEnabled, setGestureEnabled, addToast, lang } = useJasperStore();
  const [gestureLabel, setGestureLabel] = useState('');

  const lastSwipeX = useRef(null);
  const lastTrigger = useRef(0);

  // ─── Air Cursor: dispatch click at screen position ──────────────────────
  const dispatchClick = useCallback((x, y) => {
    const sx = x * window.innerWidth;
    const sy = y * window.innerHeight;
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
      setGestureLabel('');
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
        // Video element: fully hidden, never rendered in DOM
        const vid = document.createElement('video');
        vid.style.display = 'none';
        vid.style.position = 'absolute';
        vid.style.opacity = '0';
        vid.style.pointerEvents = 'none';
        vid.style.zIndex = '-1';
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
            setGestureLabel('NO_HAND');
            return;
          }

          const thumb = lm[4], idx = lm[8], mid = lm[12], wrist = lm[0];
          const pinch = Math.hypot(thumb.x - idx.x, thumb.y - idx.y);
          const open = Math.hypot(idx.y - wrist.y, mid.y - wrist.y);
          const now = Date.now();
          let g = 'TRACK';

          // ─── AIR CURSOR: mirror X (camera is mirrored) ─────────────────
          const cursorX = 1 - idx.x;
          const cursorY = idx.y;

          // ─── GESTURE DETECTION ─────────────────────────────────────────
          if (pinch < 0.055) {
            g = 'PINCH';
            if (now - lastTrigger.current > 250) {
              lastTrigger.current = now;
              dispatchClick(cursorX, cursorY);
              onGesture?.({ type: 'pinch', x: cursorX, y: cursorY });
            }
          } else {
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

  return { gestureLabel };
}
