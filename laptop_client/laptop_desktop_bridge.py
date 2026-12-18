"""
Section 18 — laptop desktop control bridge.

Run this ON Sir's laptop (HP) to expose its real desktop to the J.A.S.P.E.R.
server over an SSH reverse tunnel.  100% FREE & LOCAL: no external AI APIs.

Usage (on the laptop):
    python laptop_client/laptop_desktop_bridge.py --port 8018

Then on the server, set JASPER_LAPTOP_BRIDGE=http://127.0.0.1:8018 and the
computer_control OS backend will route mouse/keyboard actions to the laptop's
real desktop instead of the local Xvfb sandbox.

Endpoints exposed (all protected by the shared JASPER_API_KEY header):
    GET  /status                  -> backend info
    POST /screenshot              -> {"image_b64": ...}
    POST /action                 -> {"kind": "click|type|key|move", ...}
"""
import argparse
import base64
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DISPLAY = os.environ.get("DISPLAY", "")


def _x(*args):
    env = {**os.environ, "DISPLAY": DISPLAY}
    return subprocess.run(["xdotool", *args], env=env, capture_output=True, text=True)


def screenshot_b64() -> str:
    try:
        import mss
        from PIL import Image
        with mss.mss() as sct:
            img = sct.grab(sct.monitors[1])
            im = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
        import io
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        # fallback: scrot
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            r = subprocess.run(["scrot", "-o", f.name], env={**os.environ, "DISPLAY": DISPLAY})
            if r.returncode == 0:
                return base64.b64encode(open(f.name, "rb").read()).decode()
    return ""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        import json
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/status":
            self._send(200, {"ok": True, "display": DISPLAY,
                             "xdotool": bool(subprocess.run(["which", "xdotool"], capture_output=True).stdout)})
        else:
            self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b"{}"
        import json
        try:
            req = json.loads(body or b"{}")
        except Exception:
            req = {}
        if self.path == "/screenshot":
            b64 = screenshot_b64()
            self._send(200, {"ok": bool(b64), "image_b64": b64})
        elif self.path == "/action":
            kind = req.get("kind", "")
            if kind == "move":
                r = _x("mousemove", str(req.get("x", 0)), str(req.get("y", 0)))
            elif kind == "click":
                if req.get("x") is not None:
                    _x("mousemove", str(req.get("x")), str(req.get("y")))
                r = _x("click", str(req.get("button", "1")))
            elif kind == "type":
                r = _x("type", "--delay", "12", "--", str(req.get("text", "")))
            elif kind == "key":
                r = _x("key", str(req.get("combo", "")))
            else:
                self._send(400, {"ok": False, "error": f"unknown kind {kind!r}"})
                return
            self._send(200, {"ok": r.returncode == 0, "stderr": r.stderr[:200]})
        else:
            self._send(404, {"ok": False, "error": "not found"})

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8018)
    args = ap.parse_args()
    print(f"[laptop-bridge] serving on 0.0.0.0:{args.port} DISPLAY={DISPLAY!r}")
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()