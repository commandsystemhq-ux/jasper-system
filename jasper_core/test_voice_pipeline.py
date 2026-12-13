"""
JASPER Voice Pipeline Test
Tests: STT (faster-whisper) + TTS (edge-tts) roundtrip in Arabic Egyptian
"""
import asyncio
import time
import os
import subprocess
import sys

RESULTS = {}

# === TEST 1: TTS Arabic Egyptian ===
print("=" * 60)
print("TEST 1: TTS Arabic Egyptian (edge-tts ar-EG-ShakirNeural)")
print("=" * 60)

ARABIC_TEXT = "صباح الخير يا يوسف، كل الأنظمة شغالة تمام. الذاكرة عند ٤٦ جيجا والحرارة ٣٨ درجة. جاهز لأي أمر."

async def test_tts_arabic():
    import edge_tts
    communicate = edge_tts.Communicate(ARABIC_TEXT, "ar-EG-ShakirNeural")
    output_path = "/tmp/jasper_test_ar.mp3"
    start = time.time()
    await communicate.save(output_path)
    duration = time.time() - start
    file_size = os.path.getsize(output_path)
    print(f"  ✓ Generated: {output_path}")
    print(f"  ✓ Duration: {duration:.2f}s")
    print(f"  ✓ File size: {file_size/1024:.1f} KB")
    return output_path

# === TEST 2: TTS English Butler ===
print("\n" + "=" * 60)
print("TEST 2: TTS English Butler (edge-tts en-GB-RyanNeural)")
print("=" * 60)

ENGLISH_TEXT = "Good morning, sir. All systems are operational. Memory at forty-six gigabytes, temperature nominal at thirty-eight degrees Celsius. Awaiting your command."

async def test_tts_english():
    import edge_tts
    communicate = edge_tts.Communicate(ENGLISH_TEXT, "en-GB-RyanNeural")
    output_path = "/tmp/jasper_test_en.mp3"
    start = time.time()
    await communicate.save(output_path)
    duration = time.time() - start
    file_size = os.path.getsize(output_path)
    print(f"  ✓ Generated: {output_path}")
    print(f"  ✓ Duration: {duration:.2f}s")
    print(f"  ✓ File size: {file_size/1024:.1f} KB")
    return output_path

# === TEST 3: STT with faster-whisper ===
print("\n" + "=" * 60)
print("TEST 3: STT Arabic (faster-whisper large-v3)")
print("=" * 60)

def test_stt_arabic(audio_path):
    from faster_whisper import WhisperModel
    print("  Loading model (large-v3, int8, GPU)...")
    start = time.time()
    model = WhisperModel("large-v3", device="cuda", compute_type="float16")
    load_time = time.time() - start
    print(f"  ✓ Model loaded in {load_time:.1f}s")
    
    start = time.time()
    segments, info = model.transcribe(audio_path, language="ar", beam_size=5)
    transcript = " ".join(seg.text for seg in segments)
    infer_time = time.time() - start
    
    print(f"  ✓ Language detected: {info.language} (p={info.language_probability:.3f})")
    print(f"  ✓ Duration: {info.duration:.2f}s")
    print(f"  ✓ Inference time: {infer_time:.2f}s")
    print(f"  ✓ Transcript: {transcript}")
    print(f"  ✓ Original:    {ARABIC_TEXT}")
    
    # Simple similarity check
    from difflib import SequenceMatcher
    similarity = SequenceMatcher(None, transcript.lower(), ARABIC_TEXT.lower()).ratio()
    print(f"  ✓ Similarity: {similarity:.3f}")
    
    return transcript, similarity

# === TEST 4: STT English ===
print("\n" + "=" * 60)
print("TEST 4: STT English (faster-whisper large-v3)")
print("=" * 60)

def test_stt_english(audio_path):
    from faster_whisper import WhisperModel
    model = WhisperModel("large-v3", device="cuda", compute_type="float16")
    
    start = time.time()
    segments, info = model.transcribe(audio_path, language="en", beam_size=5)
    transcript = " ".join(seg.text for seg in segments)
    infer_time = time.time() - start
    
    print(f"  ✓ Language detected: {info.language} (p={info.language_probability:.3f})")
    print(f"  ✓ Inference time: {infer_time:.2f}s")
    print(f"  ✓ Transcript: {transcript}")
    print(f"  ✓ Original:   {ENGLISH_TEXT}")
    
    from difflib import SequenceMatcher
    similarity = SequenceMatcher(None, transcript.lower(), ENGLISH_TEXT.lower()).ratio()
    print(f"  ✓ Similarity: {similarity:.3f}")
    
    return transcript, similarity

# === RUN ===
async def main():
    # TTS tests
    ar_audio = await test_tts_arabic()
    en_audio = await test_tts_english()
    
    # STT tests
    ar_transcript, ar_sim = test_stt_arabic(ar_audio)
    en_transcript, en_sim = test_stt_english(en_audio)
    
    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  Arabic TTS→STT similarity: {ar_sim:.3f}")
    print(f"  English TTS→STT similarity: {en_sim:.3f}")
    print(f"  Arabic audio: {os.path.getsize(ar_audio)/1024:.1f} KB")
    print(f"  English audio: {os.path.getsize(en_audio)/1024:.1f} KB")
    print(f"\n  VERDICT: {'PASS' if ar_sim > 0.7 and en_sim > 0.7 else 'NEEDS REVIEW'}")

if __name__ == "__main__":
    asyncio.run(main())
