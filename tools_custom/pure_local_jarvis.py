import ast
import re
from pathlib import Path

p = Path("/home/ubuntu/jasper/jasper_core/voice_pipeline.py")
t = p.read_text(encoding="utf-8")

# Completely rewrite class TTS to use Kokoro JARVIS Blend for BOTH primary and fallback (0% cloud)
pure_local_tts = '''class TTS:
    """
    Text-to-Speech — 100% LOCAL on NVIDIA L40S CUDA (<50ms).
    Primary & Fallback are both locked to the Kokoro 50/50 JARVIS Blend.
    Zero cloud dependencies, zero Microsoft, zero internet required.
    """
    def __init__(self):
        self.kokoro = KokoroJarvisTTS(device="cuda")
        self._cache = {}

    @staticmethod
    def _cache_key(text: str) -> str:
        return (text or "").strip().lower()

    def precache(self) -> int:
        return 0

    def synthesize_wav(self, text: str, lang: str = "en", voice: Optional[str] = None) -> tuple[bytes, str]:
        try:
            wb = self.kokoro.synth_wav_bytes(text)
            mp3 = _wav_to_mp3(wb)
            if mp3:
                return mp3, "kokoro/jarvis_blend_pure_local"
        except Exception as e:
            print(f"[TTS Local Error] {e}", flush=True)
        # Even the fallback is pure local Jarvis blend!
        try:
            wb = self.kokoro.synth_wav_bytes(text)
            mp3 = _wav_to_mp3(wb)
            if mp3:
                return mp3, "kokoro/jarvis_blend_fallback_local"
        except Exception:
            pass
        return b"", "error"

    _SENT_SPLIT = re.compile(r"(?<=[.!؟?،؛:])\\s+|\\n+")

    def split_sentences(self, text: str, max_len: int = 200) -> list:
        t = (text or "").strip()
        if not t:
            return []
        if len(t) <= max_len:
            return [t]
        parts = [p.strip() for p in self._SENT_SPLIT.split(t) if p.strip()]
        chunks, cur = [], ""
        for p in parts:
            if len(p) > max_len:
                if cur:
                    chunks.append(cur)
                    cur = ""
                buf = ""
                for w in p.split(" "):
                    if buf and len(buf) + len(w) + 1 > max_len:
                        chunks.append(buf)
                        buf = w
                    else:
                        buf = (buf + " " + w).strip()
                if buf:
                    cur = buf
                continue
            if cur and len(cur) + len(p) + 1 > max_len:
                chunks.append(cur)
                cur = p
            else:
                cur = (cur + " " + p).strip()
        if cur:
            chunks.append(cur)
        return chunks

    def stream_mp3_chunks(self, text: str):
        chunks = self.split_sentences(text)
        if not chunks:
            return
        for chunk in chunks:
            try:
                wb = self.kokoro.synth_wav_bytes(chunk)
                mp3 = _wav_to_mp3(wb)
                if mp3:
                    yield mp3
            except Exception as e:
                print(f"[TTS Stream Local] {e}", flush=True)

    async def synthesize(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> tuple[bytes, str]:
        audio_bytes, engine = await asyncio.to_thread(self.synthesize_wav, text, lang, voice)
        return audio_bytes, engine
'''

idx_tts = t.find("class TTS:")
idx_pipeline = t.find("class VoicePipeline:")
assert idx_tts != -1 and idx_pipeline != -1, "Markers not found"

t = t[:idx_tts] + pure_local_tts + "\n\n# ─── Full Voice Pipeline ──────────────────────────────────────────────────────\n" + t[idx_pipeline:]

# Fix prewarm to call kokoro directly
t = t.replace(
    'self.tts.edge._synth_mp3_sync("All systems operational.")',
    'self.tts.kokoro.synth_wav_bytes("All systems operational, Sir.")'
)

# Remove EdgeTTS class entirely since we don't use it anymore
t = re.sub(r'class EdgeTTS:.*?(?=\nclass TTS:)', '', t, flags=re.DOTALL)

ast.parse(t)
p.write_text(t, encoding="utf-8")
print("Pure local Kokoro JARVIS Blend enforced. Zero cloud!")
