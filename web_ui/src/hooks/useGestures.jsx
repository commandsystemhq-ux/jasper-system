import { useEffect, useRef } from 'react';
import { useJasperStore } from '../stores/useJasperStore.js';
import { playHudTone } from './useVoice.js';

/**
 * useHandGestures — 100% hidden background camera + gesture engine.
 *
 * PRIVACY MODEL:
 *  - The <video> element is created in JS, NEVER rendered in the DOM,
 *    display:none + muted. No camera preview box exists anywhere.
 *  - `visionActive` (store) = camera running + gestures live.
 *    false  → camera tracks are STOPPED (hard lock).
 *
 * GESTURE GRAMMAR (per spec):
 *  - FIST → OPEN  (1×)            : vision ON  (immediate) + toast + ping
 *  - FIST → OPEN  (2× in 2.5s)    : vision OFF — camera tracks stopped
 *  - FIST held ≥ 2.5s             : emergency sleep (App.jsx)
 *  - PINCH                  : air-cursor click (global)
 *  - PINCH + drag (dx)        : rotate model (Hologram Workshop)
 *  - SPREAD (delta)           : zoom in/out (Hologram Workshop)
 *  - OPEN PALM (stable, no fist): toggle disassemble/assemble (Workshop)
 *  - SWIPE L/R                : navigation
 *
 * Emitted gesture objects: { type, ...payload } via the onGesture callback.
 */
export function useHandGestures(onGesture) {
  const visionActive = useJasperStore((s) => s.visionActive);
  const onGestureRef = useRef(onGesture);
  onGestureRef.current = onGesture;

  useEffect(() => {
    const store = () => useJasperStore.getState();
    const { addToast, lang } = store();
    const isMobile = window.innerWidth < 768;

    if (isMobile) {
      if (visionActive) {
        store().setVisionActive(false);
        addToast('info', lang === 'ar' ? 'الإيماءات معطلة على الموبايل' : 'Gestures off on mobile');
      }
      return undefined;
    }
    if (!visionActive) return undefined;

    let active = true, stream = null, rafId = null, hands = null, vid = null;

    // ── gesture state (refs inside the effect) ─────────────────────────────
    const lastOpen = { t: 0 };            // last FIST→OPEN transition (double detection)
    const fist = { start: null, fired: false };
    let lastPinch = null;                 // {x, y} normalized, mirrored
    let lastSpread = null;                // last spread distance
    let lastSwipeX = null;
    let lastTrigger = 0;
    const openPalm = { stable: 0, fired: false };
    let prevFist = false;

    // ─── Air Cursor: dispatch click at screen position ──────────────────────
    const dispatchClick = (x, y) => {
      const sx = x * window.innerWidth;
      const sy = y * window.innerHeight;
      const el = document.elementFromPoint(sx, sy);
      if (el) {
        el.dispatchEvent(new MouseEvent('click', {
          bubbles: true, cancelable: true, view: window,
          clientX: sx, clientY: sy,
        }));
      }
    };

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

        // Video element: created in JS, fully hidden, NEVER rendered in the DOM.
        vid = document.createElement('video');
        vid.muted = true;
        vid.style.display = 'none';
        vid.style.position = 'absolute';
        vid.style.opacity = '0';
        vid.style.pointerEvents = 'none';
        vid.srcObject = stream;
        vid.playsInline = true;
        await vid.play();

        hands = new window.Hands({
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
          const now = Date.now();
          if (!lm) {
            prevFist = false;
            fist.start = null; fist.fired = false;
            openPalm.stable = 0; openPalm.fired = false;
            lastPinch = null; lastSpread = null;
            return;
          }

          const thumb = lm[4], idx = lm[8], mid = lm[12], wrist = lm[0];
          const pinch = Math.hypot(thumb.x - idx.x, thumb.y - idx.y);
          const open = Math.hypot(idx.y - wrist.y, mid.y - wrist.y);
          const isFist = pinch > 0.055 && open < 0.22;
          const isOpenPalm = open > 0.3 && pinch > 0.12;

          // ─── VISION CONTROL: FIST → OPEN transition ───────────────────────
          if (prevFist && !isFist && open > 0.24) {
            if (now - lastOpen.t < 2500) {
              // 2× FIST→OPEN within 2.5s → hard lock: stop the camera itself
              lastOpen.t = 0;
              store().setVisionActive(false);
              addToast('warning', lang === 'ar' ? 'الرؤية متوقفة — الكاميرا مقفلة' : 'Vision OFF — camera locked');
            } else {
              // 1× FIST→OPEN → vision ON immediately + ping
              lastOpen.t = now;
              store().setVisionActive(true);
              playHudTone('ping');
              addToast('success', lang === 'ar' ? 'الرؤية نشطة' : 'Vision ON');
            }
          }
          prevFist = isFist;

          // ─── FIST HOLD ≥ 2.5s → emergency sleep ───────────────────────────
          if (isFist) {
            if (!fist.start) fist.start = now;
            else if (now - fist.start > 2500 && !fist.fired) {
              fist.fired = true;
              onGestureRef.current?.({ type: 'fist_hold' });
            }
          } else {
            fist.start = null;
            fist.fired = false;
          }

          // ─── PINCH: air-cursor click + drag delta (rotate in workshop) ────
          if (pinch < 0.055) {
            const cx = 1 - idx.x; // mirror: camera is mirrored
            const cy = idx.y;
            if (lastPinch) {
              const dx = cx - lastPinch.x;
              if (Math.abs(dx) > 0.012) onGestureRef.current?.({ type: 'pinch_drag', dx });
            }
            lastPinch = { x: cx, y: cy };
            if (now - lastTrigger > 250) {
              lastTrigger = now;
              dispatchClick(cx, cy);
              onGestureRef.current?.({ type: 'pinch', x: cx, y: cy });
            }
          } else {
            lastPinch = null;
            // ─── SPREAD: zoom delta ─────────────────────────────────────────
            if (pinch > 0.24) {
              if (lastSpread !== null) {
                const delta = pinch - lastSpread;
                if (Math.abs(delta) > 0.02) onGestureRef.current?.({ type: 'spread', dist: pinch, delta });
              }
              lastSpread = pinch;
            } else {
              lastSpread = null;
            }
          }

          // ─── OPEN PALM (stable, not right after a fist) → disassemble ─────
          if (isOpenPalm) {
            if (!openPalm.stable) openPalm.stable = now;
            else if (now - openPalm.stable > 350 && !openPalm.fired && now - lastOpen.t > 700) {
              openPalm.fired = true;
              onGestureRef.current?.({ type: 'open_palm' });
            }
          } else {
            openPalm.stable = 0;
            openPalm.fired = false;
          }

          // ─── SWIPE L/R ────────────────────────────────────────────────────
          if (lastSwipeX !== null && now - lastTrigger > 1000) {
            const dx = idx.x - lastSwipeX;
            if (Math.abs(dx) > 0.16) {
              lastTrigger = now;
              onGestureRef.current?.({ type: dx > 0 ? 'swipe_l' : 'swipe_r' });
            }
          }
          lastSwipeX = idx.x;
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
        addToast('warning', lang === 'ar' ? 'الكاميرا غير متاحة — الرؤية متوقفة' : 'Camera unavailable — vision off');
        store().setVisionActive(false);
      }
    }

    init();
    return () => {
      active = false;
      if (rafId) cancelAnimationFrame(rafId);
      try { hands?.close(); } catch {}
      stream?.getTracks().forEach((t) => t.stop());
      stream = null;
    };
  }, [visionActive]);

  return { visionActive };
}
