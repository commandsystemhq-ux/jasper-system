# JASPER OS — Master Execution Plan v3

## Status: IN PROGRESS
## Started: 2026-12-13
## Rule: Each task = build ✓ + test ✓ + screenshot ✓ → git commit

---

## P0 — Foundation (الأساس)
- [x] 0.1: Audit existing code, git status, GPU state
- [ ] 0.2: Install Three.js + @react-three/fiber + @react-three/drei + @react-three/postprocessing
- [ ] 0.3: Install zustand for state management
- [ ] 0.4: Create proper router with 8 module pages (Command, Workshop, Voice, Security, Memory, Training, Analytics, Config)
- [ ] 0.5: Create global store (zustand) — mood, activeModule, voiceState, systemStats
- [ ] 0.6: Create Layout component (top bar + bottom status + RTL)
- [ ] 0.7: Create each module page with proper content
- [ ] 0.8: Add i18n foundation (AR default, EN secondary)
- [ ] 0.9: Build + lint + screenshot (desktop/mobile/tablet)
- [ ] 0.10: Git commit

## P1 — Voice Pipeline (الصوت)
- [ ] 1.1: Install faster-whisper, edge-tts, piper-tts, silero-vad, openwakeword, resemblyzer
- [ ] 1.2: Build STT test — Egyptian Arabic sentence → transcribe → compare
- [ ] 1.3: Build TTS test — Arabic text → audio → measure duration
- [ ] 1.4: Build wake word detection pipeline
- [ ] 1.5: Build full voice loop: wake → VAD → STT → LLM → TTS
- [ ] 1.6: Voice module UI (mic button, waveform, transcript display)
- [ ] 1.7: Test + screenshot + commit

## P2 — Vision & Gestures (الرؤية والإيماءات)
- [ ] 2.1: Install mediapipe
- [ ] 2.2: Build gesture recognizer (pinch, spread, thumbs, point, palm, fist, double-tap, glance)
- [ ] 2.3: Build GestureOverlay component (hand skeleton points)
- [ ] 2.4: Wire gestures to UI actions
- [ ] 2.5: Test + screenshot + commit

## P3 — Workshop (الورشة)
- [ ] 3.1: Build HologramViewer (Three.js 3D model viewer)
- [ ] 3.2: Build PartSelector + ControlPanel
- [ ] 3.3: X-Ray mode + Disassemble animation
- [ ] 3.4: CadQuery → STL pipeline
- [ ] 3.5: PyBullet physics validation
- [ ] 3.6: Voice commands for workshop
- [ ] 3.7: Test + screenshot + commit

## P4 — The Judge (الحَكَم)
- [ ] 4.1: Best-of-N sampling (5 samples)
- [ ] 4.2: Semantic Entropy calculation
- [ ] 4.3: Contradiction detection → "مش عارف"
- [ ] 4.4: Reviewer swarm (independent reviewer → fixer → accountant)
- [ ] 4.5: Hypothesis + fast-check property tests
- [ ] 4.6: gitleaks integration
- [ ] 4.7: Test + commit

## P5 — Evolution (التطور)
- [ ] 5.1: night_shift trace collector
- [ ] 5.2: Unsloth LoRA training pipeline
- [ ] 5.3: Personal exam benchmark
- [ ] 5.4: OpenEvolve tool evolution
- [ ] 5.5: Weekly model upgrade guard
- [ ] 5.6: Test + commit

## P6 — Integration (التكامل)
- [ ] 6.1: FastAPI + WebSocket server
- [ ] 6.2: Endpoints: /status /memory /security /training
- [ ] 6.3: PWA manifest + service worker
- [ ] 6.4: cloudflared tunnel
- [ ] 6.5: n8n automation
- [ ] 6.6: Test + commit

## P7 — Personality (الشخصية)
- [ ] 7.1: 4 moods + autoMood system
- [ ] 7.2: Morning/Evening rituals
- [ ] 7.3: SharedMemories + InsideJokes
- [ ] 7.4: Wake sequence + Success/Error moments
- [ ] 7.5: Full i18n (AR/EN)
- [ ] 7.6: Test + commit

## P8 — Overlay (الطبقة)
- [ ] 8.1: Tauri fullscreen/frameless/transparent
- [ ] 8.2: Command Palette Ctrl+K
- [ ] 8.3: AR/EN toggle button
- [ ] 8.4: Test + commit

## P9 — Ambient AI (الذكاء المحيطي)
- [ ] 9.1: pyVHR heart rate from camera
- [ ] 9.2: MediaPipe Pose → posture/fatigue
- [ ] 9.3: Proactive care system
- [ ] 9.4: Dreaming (nightly memory consolidation)
- [ ] 9.5: Scene Memory (Gaussian Splatting)
- [ ] 9.6: Lip-sync orb
- [ ] 9.7: Test + commit

## P10 — Personal Benchmark (الامتحان الشخصي)
- [ ] 10.1: Define Youssef's real task benchmark
- [ ] 10.2: Weekly auto-run + scoring
- [ ] 10.3: Confidence labels [اتنفذ✓/اتبحث✓/رأي⚠/مش عارف✗]
- [ ] 10.4: Test + commit

---

## Final
- [ ] FINAL_REPORT.md
- [ ] git add -A && commit && pull --rebase && push
