# JASPER — DECISIONS LOG
## كل قرار اتخد ولماذا — بدون أسئلة، بدون تردد

---

## P0 — التأسيس

| # | القرار | السبب |
|---|--------|-------|
| 0.1 | Tailwind 3.4 (مش 4) | Tailwind 4 غيّر نظام الـconfig بالكامل (CSS-based). المشروع شغال ومستقر بـ3.4. الترقية هتكسر كل الـstyles. القرار: نكمل بـ3.4 ونسجل الترقية كـbacklog. |
| 0.2 | Vite 8 (مش 6) | Vite 8 هو الأحدث المستقر. أسرع من 6. كل الـplugins متوافقة. |
| 0.3 | TypeScript 7 strict | الأحدث. `erasableSyntaxOnly` + `noUnusedLocals` + `noUnusedParameters` = جودة أعلى. |
| 0.4 | i18n مخصص (مش react-i18next) | react-i18next ثقيل (200KB+) ومفيش مبرر لـ 2 لغة. نظامنا الحالي: object + function = 0 dependencies. |
| 0.5 | Zustand (مش Redux/Context) | أخف، أسرع، بدون boilerplate. مثالي لـ state management في SPA. |
| 0.6 | Three.js + @react-three/fiber | أفضل نظام 3D في React. Declarative + GPU-accelerated. |
| 0.7 | framer-motion (مش CSS animations) | Spring physics + gesture support + AnimatePresence. سينمائي مش كرتوني. |
| 0.8 | lucide-react (مش emoji) | أيقونات SVG حادة، متسقة، قابلة للتخصيص. |
| 0.9 | FastAPI + WebSocket | Python async = مثالي للـAI pipeline. WebSocket = real-time. |
| 0.10 | Ollama (مش vLLM) | أبسط، أخف، كافي للـL40S. jasper-brain model شغال. |
| 0.11 | cloudflared tunnel (مش nginx) | بدون ports مفتوحة. آمن. مجاني. |
| 0.12 | بدون Docker | Docker مش مثبّت. الـserver شغال مباشرة. أبسط وأخف. |

---

## P1 — الصوت

| # | القرار | السبب |
|---|--------|-------|
| 1.1 | faster-whisper large-v3 | أسرع 4x من Whisper الأصلي. CTranslate2 backend. دقة عالية. |
| 1.2 | edge-tts ar-EG-SanaNeural | صوت مصري طبيعي جداً. مجاني. بدون GPU. |
| 1.3 | Silero VAD | أخف VAD متاح. CPU فقط. دقة عالية. |
| 1.4 | openWakeWord | يدعم التدريب الشخصي. خفيف. بدون GPU. |
| 1.5 | resemblyzer | بصمة صوتية بسيطة. تفرّق بين صوتك وصوت تاني. |
| 1.6 | Auto-language detection | faster-whisper بيكشف اللغة تلقائياً. |

---

## P2 — الرؤية

| # | القرار | السبب |
|---|--------|-------|
| 2.1 | MediaPipe Hands | 21 نقطة، 60fps، CPU-only. الأفضل للإيماءات. |
| 2.2 | MediaPipe FaceMesh | 468 نقطة. تتبع وجه دقيق. |
| 2.3 | MediaPipe Iris | تتبع عين + تقدير بُعد. |
| 2.4 | MediaPipe Pose | 33 نقطة. تتبع جسم كامل. |

---

## P3 — الورشة

| # | القرار | السبب |
|---|--------|-------|
| 3.1 | @react-three/fiber + drei | 3D في React. OrbitControls + Environment + postprocessing. |
| 3.2 | @react-three/postprocessing | Bloom + scanlines + glitch. تأثيرات سينمائية. |
| 3.3 | CadQuery (كود → STL) | بارامتري. كود = تصميم. |
| 3.4 | PyBullet (headless) | محاكاة فيزيائية. بدون GUI. |

---

## P4 — الحَكَم

| # | القرار | السبب |
|---|--------|-------|
| 4.1 | Best-of-N (N=5) | ولّد 5 حلول → اختبرهم → اختار الفايز. |
| 4.2 | Semantic Entropy | 5 عينات. تناقض = "مش عارف". تسق = ثقة عالية. |
| 4.3 | Reviewer swarm | بنّاء → مراجع → مصلح → محاسب. |
| 4.4 | تصنيف الردود | [اتنفذ✓/اتبحث✓/رأي⚠/مش عارف✗] |

---

## P5 — التطور

| # | القرار | السبب |
|---|--------|-------|
| 5.1 | Unsloth LoRA | أسرع 2x. ذاكرة أقل. UI مجاني. |
| 5.2 | OpenEvolve | تطور وراثي للكود. open-source AlphaEvolve. |
| 5.3 | night_shift | جمع traces → تدريب → امتحان → تركيب. |

---

## P6 — التكامل

| # | القرار | السبب |
|---|--------|-------|
| 6.1 | FastAPI + WebSocket | Already running. |
| 6.2 | PWA (manifest + SW) | قابل للتثبيت. offline support. |
| 6.3 | cloudflared tunnel | Already installed. |

---

## P7 — الشخصية

| # | القرار | السبب |
|---|--------|-------|
| 7.1 | 4 مزاجات | جاد/صديق/فيلسوف/ساخر. |
| 7.2 | طقوس صباحية/مسائية | "صباح الخير" → brief. "نام" → 3 أسئلة. |
| 7.3 | SharedMemories | لحظات خاصة. |

---

## P8 — الـOverlay

| # | القرار | السبب |
|---|--------|-------|
| 8.1 | Tauri (مش Electron) | 10-30MB. WebView أصلي. آمن. |
| 8.2 | Command Palette Ctrl+K | fuzzy search. |
| 8.3 | Wake Sequence سينمائي | ضلمة → نقطة → حلقات → تجمع → صوت. |

---

## IRON_GATE — قرارات مستنّية موافقة يوسف

| # | القرار | السبب |
|---|--------|-------|
| G.1 | نشر على jas.command-system.online | نشر خارجي — IRON_GATE |
| G.2 | تفعيل n8n للأتمتة | أتمتة خارجية — IRON_GATE |
| G.3 | تفعيل Matrix للـnotifications | رسائل حقيقية — IRON_GATE |
| G.4 | جيش الموبايلات كحساسات | أجهزة خارجية — IRON_GATE |

---

## سجل التغيرات

| التاريخ | القرار | السبب |
|---------|--------|-------|
| 2026-12-13 | Tailwind 3.4 (مش 4) | استقرار + توافق |
| 2026-12-13 | i18n مخصص | أخف + كافي |
| 2026-12-13 | بدون Docker | مش مثبّت + أبسط |
