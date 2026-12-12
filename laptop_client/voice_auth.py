import os, json
import numpy as np
from scipy.fft import dct

PROFILE_PATH = os.path.expanduser("~/.jasper_voiceprint.json")

def _hz_to_mel(hz): return 2595.0 * np.log10(1.0 + hz / 700.0)
def _mel_to_hz(mel): return 700.0 * (10.0**(mel / 2595.0) - 1.0)

def extract_voice_embedding(audio: np.ndarray, sr: int = 16000) -> np.ndarray:
    """استخراج بصمة MFCC + Delta لصوت المتحدث باستخدام numpy و scipy فقط"""
    audio = np.asarray(audio, dtype=np.float32).flatten()
    if len(audio) < sr // 4:
        raise ValueError("المقطع الصوتي قصير جداً!")
    audio = audio / (np.max(np.abs(audio)) + 1e-8)

    # إزالة السكوت في البداية والنهاية
    active = np.abs(audio) > 0.03
    if np.any(active):
        idx = np.where(active)[0]
        audio = audio[idx[0]:idx[-1] + 1]
    if len(audio) < 800:
        raise ValueError("مفيش كلام واضح في الصوت!")

    frame_len, hop, n_fft, n_mels = 400, 160, 512, 26
    num_frames = max(1, 1 + (len(audio) - frame_len) // hop)
    frames = np.stack([
        audio[i * hop : i * hop + frame_len] * np.hanning(frame_len)
        if i * hop + frame_len <= len(audio)
        else np.pad(audio[i * hop:], (0, frame_len - len(audio[i * hop:]))) * np.hanning(frame_len)
        for i in range(num_frames)
    ])

    pow_spec = (np.abs(np.fft.rfft(frames, n=n_fft)) ** 2) / n_fft
    mels = np.linspace(_hz_to_mel(80), _hz_to_mel(7600), n_mels + 2)
    bins = np.floor((n_fft + 1) * _mel_to_hz(mels) / sr).astype(int)

    fbank = np.zeros((n_mels, n_fft // 2 + 1))
    for m in range(1, n_mels + 1):
        l, c, r = bins[m - 1], bins[m], bins[m + 1]
        for k in range(l, c):
            if c > l: fbank[m - 1, k] = (k - l) / (c - l)
        for k in range(c, r):
            if r > c: fbank[m - 1, k] = (r - k) / (r - c)

    mel_energy = np.log(np.dot(pow_spec, fbank.T) + 1e-8)
    mfcc = dct(mel_energy, type=2, axis=1, norm="ortho")[:, 1:21]  # 20 معامل صوتي
    vec = np.concatenate([mfcc.mean(axis=0), mfcc.std(axis=0)])
    norm = np.linalg.norm(vec)
    return (vec / norm) if norm > 0 else vec

class MultiMoodVoiceAuth:
    """بصمة ذكية بتخزن 4 نبرات لصوتك (عادي، هادي، عالي، وتخين الصبح)"""
    def __init__(self, profile_path: str = PROFILE_PATH, threshold: float = 0.80):
        self.profile_path = profile_path
        self.threshold = threshold
        self.moods = self._load()

    def _load(self) -> dict:
        if os.path.exists(self.profile_path):
            return json.load(open(self.profile_path, "r", encoding="utf-8"))
        return {}

    def enroll_mood(self, mood_name: str, audio: np.ndarray, sr: int = 16000) -> dict:
        emb = extract_voice_embedding(audio, sr).tolist()
        self.moods[mood_name] = emb
        json.dump(self.moods, open(self.profile_path, "w", encoding="utf-8"), indent=2)
        return {"mood": mood_name, "total_moods": len(self.moods)}

    def verify(self, audio: np.ndarray, sr: int = 16000, sensitive_action: bool = False) -> dict:
        if not self.moods:
            return {"authorized": True, "score": 1.0, "matched_mood": "unenrolled", "require_pin": sensitive_action}
        emb = extract_voice_embedding(audio, sr)
        best_mood, best_score = "", -1.0
        for mood, ref in self.moods.items():
            score = float(np.dot(emb, np.asarray(ref, dtype=np.float32)))
            if score > best_score:
                best_score, best_mood = score, mood
        ok = best_score >= self.threshold
        return {
            "authorized": ok,
            "score": round(best_score, 3),
            "matched_mood": best_mood,
            "require_pin": sensitive_action  # الأوامر الخطرة تطلب PIN وتأكيد شاشة حتى لو الصوت صح!
        }
