"""
JASPER Windows Laptop Voice Client (تشتغل على لابتوبك HP في أوضتك بعد ربط السيرفر)
- يسمعك بالمصري (faster-whisper)
- يتأكد من بصمتك متعددة النبرات (voice_auth.py) + PIN للأوامر الحساسة
- ينطق الرد بصوت Mohammed المحلي (VoiceTut-TTS عبر /api/tts) — fallback edge-tts
- WakeDaemon: تسقيفة + "جاسبر" + بصمتك → يفتح Command Center وينطق "أنا هنا"
"""
import os, asyncio, tempfile, threading, webbrowser, requests
import numpy as np
import sounddevice as sd
import edge_tts
from faster_whisper import WhisperModel
from voice_auth import MultiMoodVoiceAuth
from wake_detector import detect_wake

JASPER_SERVER_URL = os.getenv("JASPER_SERVER_URL", "http://127.0.0.1:11434/api/chat")
JASPER_MODEL = os.getenv("JASPER_MODEL", "jasper-brain")
COMMAND_CENTER_URL = os.getenv("JASPER_WEB_URL", "https://jas.command-system.online/#/")
JASPER_TTS_URL = os.getenv("JASPER_TTS_URL", "https://jas.command-system.online/api/tts")
WAKE_WORD = "Jarvis"  # clap + "Jarvis" (or "جاسبر") wakes the desktop
SR = 16000

# One mic at a time: the interactive loop and the WakeDaemon share the input device.
rec_lock = threading.Lock()
# faster-whisper (ctranslate2) is NOT thread-safe for concurrent transcribe calls.
transcribe_lock = threading.Lock()

def record_phrase(seconds: float = 5.0) -> np.ndarray:
    print(f"🎙️ اتكلم الآن ({seconds} ثواني)...")
    with rec_lock:
        audio = sd.rec(int(seconds * SR), samplerate=SR, channels=1, dtype="float32")
        sd.wait()
    return audio.flatten()

def _play_mp3(path: str):
    try:
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            sd.sleep(100)
        pygame.mixer.quit()
    except Exception:
        os.startfile(path)  # على Windows يفتحها فوراً لو pygame مش متثبتة

def speak_out(text: str):
    """Speak with the pure British baritone (en-GB-RyanNeural) — the official J.A.R.V.I.S. voice."""
    out_mp3 = os.path.join(tempfile.gettempdir(), "jasper_pc_reply.mp3")
    try:
        r = requests.post(JASPER_TTS_URL, json={"text": text, "lang": "en", "voice": "en-GB-RyanNeural"}, timeout=30)
        if r.ok and r.content:
            with open(out_mp3, "wb") as f:
                f.write(r.content)
            _play_mp3(out_mp3)
            return
    except Exception:
        pass
    # Fallback: edge-tts (pure British baritone)
    asyncio.run(edge_tts.Communicate(text, "en-GB-RyanNeural").save(out_mp3))
    _play_mp3(out_mp3)

class WakeDaemon:
    """Background listener: clap + "جاسبر" + Youssef's voiceprint → open Command Center."""
    def __init__(self, auth: MultiMoodVoiceAuth, whisper: WhisperModel, chunk_sec: float = 3.0):
        self.auth = auth
        self.whisper = whisper
        self.chunk_sec = chunk_sec
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def _handle_wake(self, audio: np.ndarray):
        try:
            check = self.auth.verify(audio, SR)
        except Exception as e:
            print(f"⛔ 'جاسبر' اتقال بس فحص البصمة فشل: {e}")
            return
        if not check["authorized"]:
            print(f"⛔ 'جاسبر' اتقال بس الصوت مش متطابق (score={check['score']}) — متفتحش.")
            return
        print(f"✅ Wake confirmed ({check['matched_mood']} | score={check['score']})")
        webbrowser.open(COMMAND_CENTER_URL)
        speak_out("At your service, Sir.")

    def run(self):
        print(f"👂 WakeDaemon active — clap + 'Jarvis' (or 'جاسبر') wakes J.A.R.V.I.S.")
        while not self._stop.is_set():
            if rec_lock.locked():
                self._stop.wait(0.5)  # interactive loop is recording — don't fight for the mic
                continue
            try:
                audio = sd.rec(int(self.chunk_sec * SR), samplerate=SR, channels=1, dtype="float32")
                sd.wait()
                audio = audio.flatten()
            except Exception:
                break
            if self._stop.is_set():
                break
            try:
                with transcribe_lock:
                    r = detect_wake(audio, SR, whisper_model=self.whisper)
                if r["woken"]:
                    self._handle_wake(audio)
            except Exception as e:
                print(f"[WakeDaemon] error: {e}")

def enroll_youssef_4_moods(auth: MultiMoodVoiceAuth):
    moods = [
        ("normal", "قول: أهلاً يا جاسبر أنا يوسف بصوتي العادي"),
        ("calm_quiet", "قول بهدوء وواطي: جاسبر افتح ورشة التصميم"),
        ("loud_angry", "قول بصوت عالي وحماسي: جاسبر نفذ المهمة فوراً!"),
        ("morning_deep", "تخّن صوتك زي الصبح وقول: صباح الخير يا جاسبر")
    ]
    for name, prompt in moods:
        input(f"\nاضغط Enter لتسجيل نبرة [{name}] -> {prompt}")
        audio = record_phrase(4.0)
        res = auth.enroll_mood(name, audio, SR)
        print("✅ تم حفظ:", res)

def main():
    auth = MultiMoodVoiceAuth(threshold=0.80)
    if not auth.moods:
        print("👋 أول مرة تشغّل الصوت! هنسجل 4 نبرات لصوتك عشان نعرفك في كل حالاتك:")
        enroll_youssef_4_moods(auth)

    whisper = WhisperModel("small", device="cpu", compute_type="int8")

    # WakeDaemon: clap + "جاسبر" + voiceprint → opens the Command Center
    daemon = WakeDaemon(auth, whisper)
    threading.Thread(target=daemon.run, daemon=True).start()

    print(f"\n🟢 J.A.R.V.I.S. ready on the laptop! (Press Enter to speak, or type q to quit)")

    while True:
        cmd = input("\n[Enter للتكلم | q للخروج]: ").strip().lower()
        if cmd == "q":
            break
        audio = record_phrase(5.0)
        check = auth.verify(audio, SR)
        if not check["authorized"]:
            print(f"⛔ صوت غير متطابق (score={check['score']}). لو إنت يوسف أعد التسجيل أو استخدم PIN.")
            continue

        with transcribe_lock:
            segs, _ = whisper.transcribe(audio, language="ar", beam_size=3)
        segs = list(segs)
        text = " ".join(s.text.strip() for s in segs).strip()
        print(f"👂 سمعتك ({check['matched_mood']} | score={check['score']}): {text}")
        if not text:
            continue

        r = requests.post(JASPER_SERVER_URL, json={
            "model": JASPER_MODEL,
            "messages": [
                {"role": "system", "content": "You are J.A.R.V.I.S., Youssef's elite British AI butler. Address him as 'Sir' with calm, precise British English. Be concise, no symbols."},
                {"role": "user", "content": text}
            ],
            "think": False, "stream": False
        }, timeout=90)
        reply = r.json()["message"]["content"].strip()
        print(f"🤖 JASPER: {reply}")
        speak_out(reply)

    daemon.stop()

if __name__ == "__main__":
    main()
