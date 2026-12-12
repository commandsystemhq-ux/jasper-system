"""
JASPER Windows Laptop Voice Client (تشتغل على لابتوبك HP في أوضتك بعد ربط السيرفر)
- يسمعك بالمصري (faster-whisper)
- يتأكد من بصمتك متعددة النبرات (voice_auth.py) + PIN للأوامر الحساسة
- ينطق الرد بصوت شاكر المصري (edge-tts ar-EG-ShakirNeural)
"""
import os, asyncio, tempfile, requests
import numpy as np
import sounddevice as sd
import edge_tts
from faster_whisper import WhisperModel
from voice_auth import MultiMoodVoiceAuth

JASPER_SERVER_URL = os.getenv("JASPER_SERVER_URL", "http://127.0.0.1:11434/api/chat")
JASPER_MODEL = os.getenv("JASPER_MODEL", "jasper-brain")
WAKE_WORD = "جاسبر"
SR = 16000

def record_phrase(seconds: float = 5.0) -> np.ndarray:
    print(f"🎙️ اتكلم الآن ({seconds} ثواني)...")
    audio = sd.rec(int(seconds * SR), samplerate=SR, channels=1, dtype="float32")
    sd.wait()
    return audio.flatten()

def speak_out(text: str):
    out_mp3 = os.path.join(tempfile.gettempdir(), "jasper_pc_reply.mp3")
    asyncio.run(edge_tts.Communicate(text, "ar-EG-ShakirNeural").save(out_mp3))
    try:
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(out_mp3)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            sd.sleep(100)
        pygame.mixer.quit()
    except Exception:
        os.startfile(out_mp3)  # على Windows يفتحها فوراً لو pygame مش متثبتة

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
    print(f"\n🟢 JASPER مستعد على اللابتوب! (اضغط Enter للتكلم، أو اكتب q للخروج)")

    while True:
        cmd = input("\n[Enter للتكلم | q للخروج]: ").strip().lower()
        if cmd == "q":
            break
        audio = record_phrase(5.0)
        check = auth.verify(audio, SR)
        if not check["authorized"]:
            print(f"⛔ صوت غير متطابق (score={check['score']}). لو إنت يوسف أعد التسجيل أو استخدم PIN.")
            continue

        segs, _ = whisper.transcribe(audio, language="ar", beam_size=3)
        text = " ".join(s.text.strip() for s in segs).strip()
        print(f"👂 سمعتك ({check['matched_mood']} | score={check['score']}): {text}")
        if not text:
            continue

        r = requests.post(JASPER_SERVER_URL, json={
            "model": JASPER_MODEL,
            "messages": [
                {"role": "system", "content": "أنت جاسبر مساعد يوسف. رد بالمصري باختصار وبدون رموز."},
                {"role": "user", "content": text}
            ],
            "think": False, "stream": False
        }, timeout=90)
        reply = r.json()["message"]["content"].strip()
        print(f"🤖 JASPER: {reply}")
        speak_out(reply)

if __name__ == "__main__":
    main()
