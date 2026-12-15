
// Suppress noisy MediaPipe internal warnings in console
if (typeof console !== 'undefined') {
  const origWarn = console.warn;
  console.warn = (...args) => {
    if (args[0] && typeof args[0] === 'string' && (args[0].includes('dependency:') || args[0].includes('tflite') || args[0].includes('wasm'))) return;
    origWarn(...args);
  };
}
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

/**
 * useGazeAwareness — 100% hidden background face + gaze engine (MediaPipe FaceMesh).
 *
 *  • A face FACING the camera (nose centred between the eyes, close enough)
 *    → `gazeFacing = true`  → Jasper responds IMMEDIATELY, no wake word.
 *  • Face turned away / absent → `gazeFacing = false` → only a hand clap or
 *    "يا جاسبر" / "يلا نبدأ" gets through (gate lives in useVoice.js).
 *  • Gaze WAKE: while the cinematic state is sleep/prewake, a stable facing
 *    face (~450ms) triggers the full light-bloom wake sequence.
 *
 *  The <video> is created in JS, never rendered — same privacy model as hands.
 */
export function useGazeAwareness() {
  const visionActive = useJasperStore((s) => s.visionActive);

  useEffect(() => {
    if (window.innerWidth < 768) return undefined; // mobile: skip (same as hands)
    if (!visionActive) return undefined;

    let active = true, stream = null, rafId = null, faceMesh = null, vid = null;
    let facingStreak = 0;
    let lastEval = 0;
    let lastFaceVerify = 0;
    let faceVerifyBusy = false;

    // ── Face LOCK: grab a hidden-camera frame → /api/face/verify ────────────
    const captureFrame = () => {
      if (!vid || vid.readyState < 2) return null;
      const canvas = document.createElement('canvas');
      canvas.width = 320; canvas.height = 240;
      const ctx = canvas.getContext('2d');
      try {
        ctx.drawImage(vid, 0, 0, 320, 240);
        return canvas.toDataURL('image/jpeg', 0.7).split(',')[1];
      } catch { return null; }
    };
    const verifyOwnerFace = () => {
      const st = useJasperStore.getState();
      const { apiUrl, apiKey } = st;
      if (!apiUrl || faceVerifyBusy) return;
      const b64 = captureFrame();
      if (!b64) return;
      faceVerifyBusy = true;
      fetch(`${apiUrl}/api/face/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
        body: JSON.stringify({ frame_b64: b64 }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          if (d) useJasperStore.getState().setOwnerFaceVerified(!!d.verified);
        })
        .catch(() => {})
        .finally(() => { faceVerifyBusy = false; });
    };

    async function init() {
      try {
        if (!window.FaceMesh) {
          await new Promise((res, rej) => {
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh/face_mesh.js';
            s.onload = res; s.onerror = rej;
            document.head.appendChild(s);
          });
        }
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
        if (!active) { stream.getTracks().forEach((t) => t.stop()); return; }

        vid = document.createElement('video');
        vid.muted = true;
        vid.playsInline = true;
        vid.style.cssText = 'display:none;position:absolute;opacity:0;pointer-events:none;';
        vid.srcObject = stream;
        await vid.play();

        faceMesh = new window.FaceMesh({
          locateFile: (f) => `https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh@0.4.1633559619/${f}`,
        });
        faceMesh.setOptions({
          maxNumFaces: 1,
          refineLandmarks: false,
          minDetectionConfidence: 0.6,
          minTrackingConfidence: 0.5,
        });

        faceMesh.onResults((res) => {
          if (!active) return;
          const now = Date.now();
          if (now - lastEval < 150) return; // ~6.6 Hz is plenty for gaze
          lastEval = now;
          const st = useJasperStore.getState();
          const lm = res.faceLandmarks?.[0];
          if (!lm) {
            facingStreak = 0;
            if (st.gazeFacing) st.setGazeFacing(false);
            if (st.faceDetected) st.setFaceDetected(false);
            if (st.ownerFaceVerified) st.setOwnerFaceVerified(false);
            return;
          }
          if (!st.faceDetected) st.setFaceDetected(true);

          // ── Gaze heuristic: nose-tip offset from the eye midpoint,
          //    normalised by the eye width. |yaw| < 0.22 ⇒ facing the camera.
          const leftEye = lm[33], rightEye = lm[263], nose = lm[1];
          const eyeW = Math.hypot(rightEye.x - leftEye.x, rightEye.y - leftEye.y);
          const facing = eyeW > 0.07 &&
            Math.abs(nose.x - (leftEye.x + rightEye.x) / 2) / eyeW < 0.22;

          if (facing) {
            facingStreak += 1;
            if (st.gazeFacing !== true) st.setGazeFacing(true);
            // ── Face LOCK: every ~1.5s verify it's REALLY Youssef ──
            // (a stranger sitting in his seat must NOT wake him by gaze)
            if (now - lastFaceVerify > 1500) {
              lastFaceVerify = now;
              verifyOwnerFace();
            }
            // ── Gaze WAKE: stable facing face while asleep → light bloom ──
            if (facingStreak >= 3 && (st.cinemaPhase === 'sleep' || st.cinemaPhase === 'prewake')
                && st.ownerFaceVerified) {
              facingStreak = 0;
              st.triggerWake('gaze');
            }
          } else {
            facingStreak = 0;
            if (st.gazeFacing) st.setGazeFacing(false);
          }
        });

        const loop = async () => {
          if (!active) return;
          if (vid.readyState >= 2) {
            try { await faceMesh.send({ image: vid }); } catch {}
          }
          rafId = requestAnimationFrame(loop);
        };
        loop();
      } catch {
        // camera unavailable → gaze stays off; voice + clap still work
      }
    }

    init();
    return () => {
      active = false;
      if (rafId) cancelAnimationFrame(rafId);
      try { faceMesh?.close(); } catch {}
      stream?.getTracks().forEach((t) => t.stop());
      stream = null;
    };
  }, [visionActive]);
}
