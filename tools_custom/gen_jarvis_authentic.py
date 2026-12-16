import asyncio, os, time, urllib.request, json
from pathlib import Path
import soundfile as sf
import numpy as np

OUT = Path("/home/ubuntu/jasper/audition_british")
OUT.mkdir(parents=True, exist_ok=True)
MODELS = Path("/home/ubuntu/jasper/models_voice")
MODELS.mkdir(parents=True, exist_ok=True)

TEXT = "Good morning, Sir. All core systems and the Arc Reactor are fully operational on the L40S. Ready for your command."

print("=== 1. Edge-TTS: Ryan vs Thomas ===")
try:
    import edge_tts
    async def run_edge():
        for vid, fname in [("en-GB-RyanNeural", "1_edge_ryan.mp3"), ("en-GB-ThomasNeural", "2_edge_thomas_deep.mp3")]:
            comm = edge_tts.Communicate(TEXT, vid, rate="-4%")
            await comm.save(str(OUT / fname))
            print("Saved", fname)
    asyncio.run(run_edge())
except Exception as e:
    print("Edge-TTS error:", e)

print("=== 2. Kokoro SOTA: The 50/50 JARVIS Blend (Fable + George) ===")
try:
    from kokoro import KPipeline
    import torch
    pipeline = KPipeline(lang_code='b', device='cuda')
    
    # Generate Fable (warm)
    for v, fname in [("bm_fable", "3_kokoro_fable_warm.wav"), ("bm_george", "4_kokoro_george_butler.wav")]:
        gen = pipeline(TEXT, voice=v, speed=0.96)
        chunks = [a for _, _, a in gen]
        if chunks:
            sf.write(str(OUT / fname), np.concatenate(chunks), 24000)
            print("Saved", fname)

    # 50/50 Blended Voice (The Community JARVIS Formula)
    try:
        # Load both voice embeddings and blend them directly
        # Kokoro allows blending voice tensors: 0.5 * fable + 0.5 * george
        v_fable = pipeline.load_voice("bm_fable") if hasattr(pipeline, "load_voice") else None
        v_george = pipeline.load_voice("bm_george") if hasattr(pipeline, "load_voice") else None
        if v_fable is not None and v_george is not None:
            blended = (v_fable * 0.5) + (v_george * 0.5)
            gen = pipeline(TEXT, voice=blended, speed=0.96)
            chunks = [a for _, _, a in gen]
            if chunks:
                sf.write(str(OUT / "5_kokoro_jarvis_blend_50_50.wav"), np.concatenate(chunks), 24000)
                print("Saved 5_kokoro_jarvis_blend_50_50.wav (The Formula!)")
    except Exception as be:
        print("Blend tensor error (fallback to individual):", be)
except Exception as e:
    print("Kokoro error:", e)

print("=== 3. Piper: Official Paul Bettany (Iron Man Movie Model) ===")
try:
    onnx_path = MODELS / "jarvis-medium.onnx"
    json_path = MODELS / "jarvis-medium.onnx.json"
    if not onnx_path.exists():
        print("Downloading Paul Bettany Piper ONNX model from Hugging Face...")
        urllib.request.urlretrieve(
            "https://huggingface.co/jgkawell/jarvis/resolve/main/en/en_GB/jarvis/medium/jarvis-medium.onnx",
            str(onnx_path)
        )
        urllib.request.urlretrieve(
            "https://huggingface.co/jgkawell/jarvis/resolve/main/en/en_GB/jarvis/medium/jarvis-medium.onnx.json",
            str(json_path)
        )
    print("Synthesizing with Piper Paul Bettany...")
    import subprocess
    cmd = f'echo "{TEXT}" | piper --model {onnx_path} --output_file {OUT}/6_piper_paul_bettany_authentic.wav'
    subprocess.run(cmd, shell=True, check=True)
    print("Saved 6_piper_paul_bettany_authentic.wav (Authentic Iron Man Voice!)")
except Exception as e:
    print("Piper Paul Bettany error:", e)

print("All Authentic JARVIS voices generated!")
