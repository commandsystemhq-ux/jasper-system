import ast
import re
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper")

# 1) Fix useVoice.js: Remove Gaze gate completely (voice works everywhere freely), and guarantee state resets on empty text
uv = ROOT / "web_ui" / "src" / "hooks" / "useVoice.js"
ut = uv.read_text(encoding="utf-8")

old_gate_check = """  // If awake, but neither addressed by name nor looking at screen → IGNORE (talking to someone else in the room!)
  if (!addressedToJarvis) {
    console.log('[JARVIS Gate] Ignored room chatter (not looking and name not called).');
    useJasperStore.getState().setVoiceState('listening');
    return;
  }"""

new_gate_check = """  // Gaze gate removed: JARVIS always listens when Youssef speaks.
  useJasperStore.getState().setVoiceState('thinking');"""

assert old_gate_check in ut, "old_gate_check not found"
ut = ut.replace(old_gate_check, new_gate_check, 1)

# Ensure empty text also resets voiceState to listening immediately
old_empty_chk = "    const txt = (d.text || '').trim();\n    if (!txt) { useJasperStore.getState().setVoiceState('listening'); return; }"
new_empty_chk = "    const txt = (d.text || '').trim();\n    if (!txt) { useJasperStore.getState().setVoiceState('listening'); useJasperStore.getState().setLiveLine(''); return; }"
ut = ut.replace(old_empty_chk, new_empty_chk, 1)

uv.write_text(ut, encoding="utf-8")
print("[1] Removed Gaze gate & fixed empty text state in useVoice.js")

# 2) Fix CommandCenter.jsx: Make BiometricsCapsule & Reset button clearly visible right above the reactor
cc = ROOT / "web_ui" / "src" / "pages" / "CommandCenter.jsx"
ct = cc.read_text(encoding="utf-8")

visible_capsule = """
function BiometricsCapsule() {
  const { isAwake, lang, addToast, apiUrl, apiKey } = useJasperStore();
  const [recording, setRecording] = useState(false);

  const enrollVoice = async () => {
    if (!navigator.mediaDevices?.getUserMedia) return;
    try {
      setRecording(true);
      addToast('info', 'Speak naturally for 4 seconds to register your voice...');
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.start();
      setTimeout(() => rec.stop(), 4000);
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: 'audio/wav' });
        const reader = new FileReader();
        reader.onloadend = async () => {
          const b64 = String(reader.result).split(',')[1];
          const res = await fetch(`${apiUrl}/api/voice/enroll`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'x-jasper-key': apiKey },
            body: JSON.stringify({ audio_b64: b64, note: 'Youssef enrollment' }),
          });
          const d = await res.json();
          setRecording(false);
          if (d.enrolled) addToast('success', 'Voiceprint updated successfully!');
          else addToast('warning', 'Voice sample too quiet, retry.');
        };
        reader.readAsDataURL(blob);
      };
    } catch {
      setRecording(false);
      addToast('error', 'Microphone access denied.');
    }
  };

  const resetAudio = () => {
    try {
      window.location.reload();
    } catch {
      useJasperStore.getState().setVoiceState('listening');
    }
  };

  return (
    <div className="flex items-center justify-center gap-3 my-2 z-30 relative pointer-events-auto">
      <button
        onClick={enrollVoice}
        disabled={recording}
        className="flex items-center gap-2 px-4 py-1.5 rounded-full border border-cyan-500/60 bg-black/80 text-cyan-300 text-xs font-mono hover:bg-cyan-500/20 transition-all shadow-[0_0_20px_rgba(0,217,255,0.3)]"
      >
        <Fingerprint className="w-3.5 h-3.5 text-cyan-400" />
        <span>{recording ? 'Listening (4s)...' : 'Update Voiceprint ✦'}</span>
      </button>
      <button
        onClick={resetAudio}
        className="px-3 py-1.5 rounded-full border border-red-500/50 bg-black/80 text-red-400 text-xs font-mono hover:bg-red-500/20 transition-all"
      >
        Reset Audio ↻
      </button>
    </div>
  );
}
"""

if "function BiometricsCapsule" in ct:
    # Replace old capsule with the clean visible one
    ct = re.sub(r'function BiometricsCapsule\(\) \{.*?\n\}\n', visible_capsule, ct, flags=re.DOTALL)
else:
    ct = visible_capsule + "\n" + ct
    ct = ct.replace("<SpatialHud />", "<SpatialHud />\n          <BiometricsCapsule />", 1)

cc.write_text(ct, encoding="utf-8")
print("[2] Updated CommandCenter.jsx with visible capsule & reset button")
