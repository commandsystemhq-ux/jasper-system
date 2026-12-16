from pathlib import Path

p = Path("/home/ubuntu/jasper/jasper_core/server.py")
src = p.read_text(encoding="utf-8")

labels_dict = '''    labels = {
        "1_edge_ryan.mp3": ("1. Edge-TTS Ryan (Classic)", "The British Oxford tone you liked · Cloud (~800ms)"),
        "2_edge_thomas_deep.mp3": ("2. Edge-TTS Thomas (Deep & Authoritative)", "Deeper British variant · Cloud (~800ms)"),
        "3_kokoro_fable_warm.wav": ("3. Kokoro — Fable (Warm Aristocratic British)", "Sophisticated, calm, natural · 100% LOCAL L40S (50ms)"),
        "4_kokoro_george_butler.wav": ("4. Kokoro — George (The Deep Butler)", "Deep, commanding, classic butler · 100% LOCAL L40S (50ms)"),
        "5_kokoro_jarvis_blend_50_50.wav": ("5. Kokoro — The J.A.R.V.I.S. Blend ✦", "50% Fable + 50% George linear blend · Warmth + Depth · 100% LOCAL (50ms)"),
        "6_piper_paul_bettany_authentic.wav": ("6. Piper — Paul Bettany (True Iron Man Movies Voice)", "Trained directly on Paul Bettany clips from Marvel Iron Man · 100% LOCAL ONNX (25ms)"),
    }'''

import re
src = re.sub(r'labels = \{.*?\n    \}', labels_dict, src, flags=re.DOTALL)
p.write_text(src, encoding="utf-8")
print("Updated server.py audition gallery labels.")
