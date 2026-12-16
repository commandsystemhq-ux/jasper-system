import asyncio, os, time
from pathlib import Path
import soundfile as sf

OUT = Path("/home/ubuntu/jasper/audition_british")
OUT.mkdir(parents=True, exist_ok=True)
TEXT = "Good morning, Sir. All core systems and the Arc Reactor are fully operational on the L40S. Ready for your command."

print("=== 1. Generating Edge-TTS Ryan (Reference) ===")
try:
    import edge_tts
    async def run_edge():
        comm = edge_tts.Communicate(TEXT, "en-GB-RyanNeural", rate="-4%")
        await comm.save(str(OUT / "1_edge_ryan_reference.mp3"))
        print("Saved 1_edge_ryan_reference.mp3")
    asyncio.run(run_edge())
except Exception as e:
    print("Edge-TTS error:", e)

print("=== 2. Generating Kokoro-82M Local British Voices (<50ms GPU) ===")
try:
    from kokoro import KPipeline
    # lang_code='b' for British English
    pipeline = KPipeline(lang_code='b', device='cuda')
    voices = [
        ("bm_george", "2_kokoro_bm_george_butler.wav"),
        ("bm_lewis",  "3_kokoro_bm_lewis_oxford.wav"),
        ("bm_daniel", "4_kokoro_bm_daniel_tech.wav"),
    ]
    for v_id, f_name in voices:
        t0 = time.perf_counter()
        gen = pipeline(TEXT, voice=v_id, speed=0.96)
        audios = []
        for _, _, audio in gen:
            audios.append(audio)
        if audios:
            import numpy as np
            full_audio = np.concatenate(audios)
            sf.write(str(OUT / f_name), full_audio, 24000)
            ms = (time.perf_counter() - t0) * 1000
            print(f"Saved {f_name} in {ms:.1f}ms (Super-Fast Local!)")
except Exception as e:
    print("Kokoro error:", e)

print("Audition generation complete!")
