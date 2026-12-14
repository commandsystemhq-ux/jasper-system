"""Hot QwenCleo-ASR worker for .venv_asr (JSON-line stdin/stdout)."""
import base64, json, os, sys, tempfile, time
from pathlib import Path

def _serve():
    real_stdout = sys.stdout
    sys.stdout = sys.stderr
    from qwencleo_asr import QwenCleoASR
    print("[QwenCleo-ASR] Loading model...", flush=True)
    asr = QwenCleoASR()
    print("[QwenCleo-ASR] Ready.", flush=True)
    sys.stdout = real_stdout

    tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        tmp_path = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            wav_bytes = base64.b64decode(req["wav_b64"])
            with tempfile.NamedTemporaryFile(suffix=".wav", dir=tmp_dir, delete=False) as tf:
                tf.write(wav_bytes)
                tmp_path = tf.name
            t0 = time.perf_counter()
            res = asr.transcribe(tmp_path)
            text = (getattr(res, "text", None) or str(res)).strip()
            resp = {"id": rid, "ok": True, "text": text, "language": "ar", "gen_time_sec": round(time.perf_counter() - t0, 3)}
        except Exception as e:
            resp = {"id": rid, "ok": False, "error": str(e)}
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()

if __name__ == "__main__":
    _serve()
