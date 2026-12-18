import { useEffect, useRef } from 'react';
import { useJasperStore } from '../stores/useJasperStore';
import { playHudTone } from './useVoice';

/* ─────────────────────────── MediaPipe typings ─────────────────────────── */

interface MediaPipeLandmark {
  x: number;
  y: number;
  z?: number;
}

interface MediaPipeHandsResults {
  multiHandLandmarks?: MediaPipeLandmark[][];
}

interface MediaPipeHands {
  setOptions(o: Record<string, unknown>): void;
  onResults(cb: (r: MediaPipeHandsResults) => void): void;
  send(input: { image: HTMLVideoElement }): Promise<void>;
  close(): void;
}

interface MediaPipeFaceMeshResults {
  multiFaceLandmarks?: MediaPipeLandmark[][];
  faceLandmarks?: MediaPipeLandmark[];
}

interface MediaPipeFaceMesh {
  setOptions(o: Record<string, unknown>): void;
  onResults(cb: (r: MediaPipeFaceMeshResults) => void): void;
  send(input: { image: HTMLVideoElement }): Promise<void>;
  close(): void;
}

interface SharedCam {
  stream: MediaStream;
  vid: HTMLVideoElement;
}

let sharedCamPromise: Promise<SharedCam> | null = null;
let sharedCamState: SharedCam | null = null;
let sharedCamRefs = 0;

async function acquireSharedCam(): Promise<SharedCam> {
  sharedCamRefs += 1;
  if (sharedCamState) return sharedCamState;
  if (!sharedCamPromise) {
    sharedCamPromise = (async () => {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      });
      const vid = document.createElement('video');
      vid.muted = true;
      vid.playsInline = true;
      vid.style.cssText = 'display:none;position:absolute;opacity:0;pointer-events:none;';
      vid.srcObject = stream;
      await vid.play();
      sharedCamState = { stream, vid };
      return sharedCamState;
    })().catch((e) => {
      sharedCamPromise = null;
      sharedCamRefs = Math.max(0, sharedCamRefs - 1);
      throw e;
    });
  }
  return sharedCamPromise;
}

function releaseSharedCam(): void {
  sharedCamRefs = Math.max(0, sharedCamRefs - 1);
  if (sharedCamRefs === 0 && sharedCamState) {
    try {
      sharedCamState.stream.getTracks().forEach((t) => t.stop());
    } catch {
      /* ignore */
    }
    sharedCamState = null;
    sharedCamPromise = null;
  }
}

type GestureCallback = (g: { type: string; [key: string]: unknown }) => void;

export function useHandGestures(onGesture: GestureCallback): { visionActive: boolean } {
  const visionActive = useJasperStore((s) => s.visionActive);
  const onGestureRef = useRef<GestureCallback>(onGesture);
  onGestureRef.current = onGesture;

  useEffect(() => {
    const store = () => useJasperStore.getState();
    const { addToast, lang } = store();
    if (window.innerWidth < 768) {
      if (visionActive) {
        store().setVisionActive(false);
        addToast('info', 'Gestures off on mobile');
      }
      return undefined;
    }
    if (!visionActive) return undefined;

    let active = true;
    let rafId: number | null = null;
    let hands: MediaPipeHands | null = null;
    let acquired = false;
    const lastOpen = { t: 0 };
    const fist = { start: null as number | null, fired: false };
    let smoothPinch: { x: number; y: number } | null = null;
    let lastPinch: { x: number; y: number } | null = null;
    let lastSpread: number | null = null;
    let smoothTwoHand: number | null = null;
    let lastTwoHand: number | null = null;
    let lastSwipeX: number | null = null;
    let lastTrigger = 0;
    const openPalm = { stable: 0, fired: false };
    let prevFist = false;

    const dispatchClick = (x: number, y: number) => {
      const sx = x * window.innerWidth;
      const sy = y * window.innerHeight;
      const el = document.elementFromPoint(sx, sy);
      if (el) {
        el.dispatchEvent(
          new MouseEvent('click', {
            bubbles: true,
            cancelable: true,
            view: window,
            clientX: sx,
            clientY: sy,
          }),
        );
      }
    };

    async function init() {
      try {
        const W = window as unknown as { Hands?: new (opts: { locateFile: (f: string) => string }) => MediaPipeHands };
        if (!W.Hands) {
          await new Promise<void>((res, rej) => {
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js';
            s.onload = () => res();
            s.onerror = () => rej(new Error('hands.js failed to load'));
            document.head.appendChild(s);
          });
        }
        const cam = await acquireSharedCam();
        acquired = true;
        if (!active) {
          releaseSharedCam();
          acquired = false;
          return;
        }
        const vid = cam.vid;

        hands = new W.Hands!({
          locateFile: (f) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${f}`,
        });
        hands.setOptions({
          maxNumHands: 2,
          modelComplexity: 1,
          minDetectionConfidence: 0.7,
          minTrackingConfidence: 0.65,
        });

        hands.onResults((res) => {
          if (!active) return;
          const allHands = res.multiHandLandmarks || [];
          const lm = allHands[0];
          const lm2 = allHands[1];
          const now = Date.now();
          if (!lm) {
            prevFist = false;
            fist.start = null;
            fist.fired = false;
            openPalm.stable = 0;
            openPalm.fired = false;
            smoothPinch = null;
            lastPinch = null;
            lastSpread = null;
            smoothTwoHand = null;
            lastTwoHand = null;
            return;
          }

          if (lm2) {
            const dist2 = Math.hypot(lm[8].x - lm2[8].x, lm[8].y - lm2[8].y);
            smoothTwoHand = smoothTwoHand === null ? dist2 : smoothTwoHand * 0.65 + dist2 * 0.35;
            if (lastTwoHand !== null) {
              const delta = smoothTwoHand - lastTwoHand;
              if (Math.abs(delta) > 0.012) {
                onGestureRef.current?.({ type: 'spread', dist: smoothTwoHand, delta: delta * 1.4 });
              }
            }
            lastTwoHand = smoothTwoHand;
          } else {
            smoothTwoHand = null;
            lastTwoHand = null;
          }

          const thumb = lm[4];
          const idx = lm[8];
          const mid = lm[12];
          const wrist = lm[0];
          const pinch = Math.hypot(thumb.x - idx.x, thumb.y - idx.y);
          const open = Math.hypot(idx.y - wrist.y, mid.y - wrist.y);
          const isFist = pinch > 0.055 && open < 0.22;
          const isOpenPalm = open > 0.3 && pinch > 0.12;

          if (prevFist && !isFist && open > 0.24) {
            if (now - lastOpen.t < 2500) {
              lastOpen.t = 0;
              store().setVisionActive(false);
              addToast('warning', 'Vision OFF — camera locked');
            } else {
              lastOpen.t = now;
              store().setVisionActive(true);
              playHudTone('ping');
              addToast('success', 'Vision ON');
            }
          }
          prevFist = isFist;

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

          if (pinch < 0.055) {
            const rawX = 1 - idx.x;
            const rawY = idx.y;
            smoothPinch = smoothPinch
              ? { x: smoothPinch.x * 0.6 + rawX * 0.4, y: smoothPinch.y * 0.6 + rawY * 0.4 }
              : { x: rawX, y: rawY };
            if (lastPinch) {
              const dx = smoothPinch.x - lastPinch.x;
              if (Math.abs(dx) > 0.008) onGestureRef.current?.({ type: 'pinch_drag', dx });
            }
            lastPinch = { ...smoothPinch };
            if (now - lastTrigger > 260) {
              lastTrigger = now;
              dispatchClick(smoothPinch.x, smoothPinch.y);
              onGestureRef.current?.({ type: 'pinch', x: smoothPinch.x, y: smoothPinch.y });
            }
          } else {
            smoothPinch = null;
            lastPinch = null;
            if (!lm2 && pinch > 0.24) {
              if (lastSpread !== null) {
                const delta = pinch - lastSpread;
                if (Math.abs(delta) > 0.018) onGestureRef.current?.({ type: 'spread', dist: pinch, delta });
              }
              lastSpread = pinch;
            } else {
              lastSpread = null;
            }
          }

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
            try {
              await hands?.send({ image: vid });
            } catch {
              /* ignore */
            }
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
      try {
        hands?.close();
      } catch {
        /* ignore */
      }
      if (acquired) releaseSharedCam();
    };
  }, [visionActive]);

  return { visionActive };
}

export function useGazeAwareness(): void {
  const visionActive = useJasperStore((s) => s.visionActive);

  useEffect(() => {
    if (window.innerWidth < 768) return undefined;
    if (!visionActive) return undefined;

    let active = true;
    let rafId: number | null = null;
    let faceMesh: MediaPipeFaceMesh | null = null;
    let vid: HTMLVideoElement | null = null;
    let acquired = false;
    let facingStreak = 0;
    let lastEval = 0;
    let lastFaceVerify = 0;
    let faceVerifyBusy = false;

    const captureFrame = (): string | null => {
      if (!vid || vid.readyState < 2) return null;
      const canvas = document.createElement('canvas');
      canvas.width = 320;
      canvas.height = 240;
      const ctx = canvas.getContext('2d');
      if (!ctx) return null;
      try {
        ctx.drawImage(vid, 0, 0, 320, 240);
        return canvas.toDataURL('image/jpeg', 0.7).split(',')[1];
      } catch {
        return null;
      }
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
          if (d) useJasperStore.getState().setOwnerFaceVerified(!!(d as { verified?: boolean }).verified);
        })
        .catch(() => {})
        .finally(() => {
          faceVerifyBusy = false;
        });
    };

    async function init() {
      try {
        const W = window as unknown as {
          FaceMesh?: new (opts: { locateFile: (f: string) => string }) => MediaPipeFaceMesh;
        };
        if (!W.FaceMesh) {
          await new Promise<void>((res, rej) => {
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh/face_mesh.js';
            s.onload = () => res();
            s.onerror = () => rej(new Error('face_mesh.js failed to load'));
            document.head.appendChild(s);
          });
        }
        const cam = await acquireSharedCam();
        acquired = true;
        if (!active) {
          releaseSharedCam();
          acquired = false;
          return;
        }
        vid = cam.vid;

        faceMesh = new W.FaceMesh!({
          locateFile: (f) => `https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh@0.4.1633559619/${f}`,
        });
        faceMesh.setOptions({
          maxNumFaces: 1,
          refineLandmarks: true,
          minDetectionConfidence: 0.65,
          minTrackingConfidence: 0.6,
        });

        faceMesh.onResults((res) => {
          if (!active) return;
          const now = Date.now();
          if (now - lastEval < 150) return;
          lastEval = now;
          const st = useJasperStore.getState();
          const lm = (res.multiFaceLandmarks?.[0] || res.faceLandmarks) as MediaPipeLandmark[] | undefined;
          if (!lm) {
            facingStreak = 0;
            if (st.gazeFacing) st.setGazeFacing(false);
            if (st.faceDetected) st.setFaceDetected(false);
            if (st.ownerFaceVerified) st.setOwnerFaceVerified(false);
            return;
          }
          if (!st.faceDetected) st.setFaceDetected(true);

          const leftEye = lm[33];
          const rightEye = lm[263];
          const nose = lm[1];
          const eyeW = Math.hypot(rightEye.x - leftEye.x, rightEye.y - leftEye.y);
          const facing = eyeW > 0.06 && Math.abs(nose.x - (leftEye.x + rightEye.x) / 2) / eyeW < 0.24;

          if (facing) {
            facingStreak += 1;
            if (st.gazeFacing !== true) st.setGazeFacing(true);
            if (now - lastFaceVerify > 1500) {
              lastFaceVerify = now;
              verifyOwnerFace();
            }
            if (facingStreak >= 3 && (st.cinemaPhase === 'sleep' || st.cinemaPhase === 'prewake') && st.ownerFaceVerified) {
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
          if (vid && vid.readyState >= 2) {
            try {
              await faceMesh?.send({ image: vid });
            } catch {
              /* ignore */
            }
          }
          rafId = requestAnimationFrame(loop);
        };
        loop();
      } catch {
        /* ignore */
      }
    }

    init();
    return () => {
      active = false;
      if (rafId) cancelAnimationFrame(rafId);
      try {
        faceMesh?.close();
      } catch {
        /* ignore */
      }
      if (acquired) releaseSharedCam();
    };
  }, [visionActive]);
}
