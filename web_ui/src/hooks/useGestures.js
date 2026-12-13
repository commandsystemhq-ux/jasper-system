import { useEffect, useRef, useState } from 'react';
import { useJasperStore } from '../stores/useJasperStore.js';

export function useHandGestures(onGesture) {
  const { gestureEnabled, setGestureEnabled, addToast, lang } = useJasperStore();
  const [landmarks, setLandmarks] = useState(null);
  const [gestureLabel, setGestureLabel] = useState('');
  const lastSwipeX = useRef(null), lastTrigger = useRef(0);

  useEffect(() => {
    if (!gestureEnabled) { setLandmarks(null); setGestureLabel(''); return; }
    if (window.innerWidth < 768) { addToast('info', lang === 'ar' ? 'الإيماءات معطلة على الموبايل' : 'Gestures off on mobile'); setGestureEnabled(false); return; }
    let active = true, stream = null, rafId = null;
    async function init() {
      try {
        if (!window.Hands) {
          await new Promise((res, rej) => {
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js';
            s.onload = res; s.onerror = rej; document.head.appendChild(s);
          });
        }
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
        const vid = document.createElement('video'); vid.srcObject = stream; vid.playsInline = true; await vid.play();
        const hands = new window.Hands({ locateFile: (f) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${f}` });
        hands.setOptions({ maxNumHands: 1, modelComplexity: 0, minDetectionConfidence: 0.65, minTrackingConfidence: 0.6 });
        hands.onResults((res) => {
          if (!active) return;
          const lm = res.multiHandLandmarks?.[0];
          if (!lm) { setLandmarks(null); setGestureLabel('NO_HAND'); return; }
          setLandmarks(lm);
          const thumb = lm[4], idx = lm[8], mid = lm[12], wrist = lm[0];
          const pinch = Math.hypot(thumb.x - idx.x, thumb.y - idx.y);
          const open = Math.hypot(idx.y - wrist.y, mid.y - wrist.y);
          const now = Date.now();
          let g = 'TRACK';
          if (pinch < 0.055) { g = 'PINCH'; onGesture?.({ type: 'pinch', x: idx.x, y: idx.y }); }
          else if (open < 0.22) { g = 'FIST'; if (now - lastTrigger.current > 1200) { lastTrigger.current = now; onGesture?.({ type: 'fist' }); } }
          else if (pinch > 0.24) { g = 'SPREAD'; onGesture?.({ type: 'spread', dist: pinch }); }
          if (lastSwipeX.current !== null && now - lastTrigger.current > 1000) {
            const dx = idx.x - lastSwipeX.current;
            if (Math.abs(dx) > 0.16) { g = dx > 0 ? 'SWIPE_L' : 'SWIPE_R'; lastTrigger.current = now; onGesture?.({ type: g.toLowerCase() }); }
          }
          lastSwipeX.current = idx.x; setGestureLabel(g);
        });
        const loop = async () => { if (!active) return; if (vid.readyState >= 2) { try { await hands.send({ image: vid }); } catch {} } rafId = requestAnimationFrame(loop); };
        loop();
      } catch { addToast('warning', 'Camera unavailable'); setGestureEnabled(false); }
    }
    init();
    return () => { active = false; if (rafId) cancelAnimationFrame(rafId); stream?.getTracks().forEach((t) => t.stop()); };
  }, [gestureEnabled]);
  return { landmarks, gestureLabel };
}
