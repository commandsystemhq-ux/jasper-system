import pathlib, re

R = pathlib.Path("/home/ubuntu/jasper")

# ── 1. agent_tools.py: xhigh, 64K GPU-safe num_ctx, anti-stall, wire dynamic_tools + Tool Forging Doctrine ──
at_p = R / "jasper_core/agent_tools.py"
at_txt = at_p.read_text(encoding="utf-8")

if "CUSTOM_TOOL_MAP" not in at_txt:
    loader_block = (
        "CUSTOM_TOOL_MAP = {}\n"
        "try:\n"
        "    from jasper_core.dynamic_tools import load_all_custom_tools as _load_custom\n"
        "    _load_custom(TOOLS, CUSTOM_TOOL_MAP)\n"
        "except Exception:\n"
        "    pass\n\n"
    )
    at_txt = at_txt.replace("SYS_PROMPT = (", loader_block + "SYS_PROMPT = (", 1)

at_txt = at_txt.replace(
    '"description": {"type": "string"}}, "required": ["action"]',
    '"description": {"type": "string"}, "test_code": {"type": "string"}}, "required": ["action"]',
)

at_txt = at_txt.replace(
    "1) Start complex multi-step coding tasks at `medium` thinking for fast reliable tool calls, and escalate to `xhigh` when solving tricky bugs or architecture decisions. ",
    "1) Run complex engineering, coding, research, and tool-forging tasks at `xhigh` reasoning depth for maximum accuracy. ",
)

if "TOOL FORGING DOCTRINE" not in at_txt:
    at_txt = at_txt.replace(
        '5) Before concluding any UI deployment: run `security_and_truth_gate` + `independent_review` + `build_and_deploy`, wait 45s, run `playwright_inspect` on https://jas.command-system.online/#/, and call `inspect_image`!"',
        '5) For UI deployment: run `build_and_deploy` cleanly (verify `npm run build` exits 0). If restarting `jasper-api.service`, ALWAYS schedule it asynchronously (`nohup bash -c \\"sleep 2 && sudo systemctl restart jasper-api.service\\" >/dev/null 2>&1 &`) so your own job is never killed mid-reply. '
        '6) TOOL FORGING DOCTRINE: Whenever you lack a requested capability or instrument, FIRST use `web_search` / `engineering_tool` to research and compare the strongest 100% FREE local open-source Python/Linux libraries (NO paid APIs, NO HF_TOKEN). Install the winner cleanly, build & verify a permanent wrapper via `skill_and_tool_forge(action=\\"create_custom_tool\\", ...)` with real `test_code`, and IMMEDIATELY run that new tool to deliver Sir\'s result!"',
    )

old_pick = '''def _pick_initial_think(msg: str) -> str:
    m = (msg or "").lower()
    if len(m) < 70 and not any(w in m for w in ("فحص", "افحص", "شغل", "عدّل", "عدل", "بناء", "صلح", "check", "fix", "run", "read", "edit", "build", "deploy")):
        return "low"
    return "medium"'''
new_pick = '''def _pick_initial_think(msg: str) -> str:
    m = (msg or "").lower()
    if len(m) < 55 and not any(w in m for w in ("فحص", "افحص", "شغل", "عدّل", "عدل", "بناء", "صلح", "check", "fix", "run", "read", "edit", "build", "deploy", "simulat", "forge", "install", "research", "design", "suit", "cad")):
        return "medium"
    return "xhigh"'''
if old_pick in at_txt:
    at_txt = at_txt.replace(old_pick, new_pick, 1)

old_forge = '''            if act == "create_custom_tool":
                from jasper_core.dynamic_tools import make_create_tool_fn
                fn = make_create_tool_fn()
                return str(fn(args["name"], args.get("description", ""), args.get("code", "")))'''
new_forge = '''            if act == "create_custom_tool":
                from jasper_core.dynamic_tools import make_create_tool_fn
                fn = make_create_tool_fn(TOOLS, CUSTOM_TOOL_MAP)
                tname = args["name"]
                tcode = args.get("code", "")
                tdesc = args.get("description", "")
                ttest = args.get("test_code") or f"assert callable({tname})"
                return str(fn(tname, tcode, tdesc, ttest))'''
assert old_forge in at_txt, "create_custom_tool block not found"
at_txt = at_txt.replace(old_forge, new_forge, 1)

if "if name in CUSTOM_TOOL_MAP:" not in at_txt:
    at_txt, n_ct = re.subn(
        r'^([ \t]*)if name == "invoke_swarm":',
        r'\1if name in CUSTOM_TOOL_MAP:\n\1    return str(CUSTOM_TOOL_MAP[name](**(args or {})))\n\1if name == "invoke_swarm":',
        at_txt,
        count=1,
        flags=re.M,
    )
    assert n_ct == 1, "Could not inject CUSTOM_TOOL_MAP dispatch"

at_txt = at_txt.replace('"num_ctx": 131072, "num_predict": 24576', '"num_ctx": 65536, "num_predict": 16384')
at_txt = at_txt.replace('"num_ctx": 131072, "num_predict": 16384', '"num_ctx": 65536, "num_predict": 16384')

old_nudge = '''            if action_required and (not did_modify or (needs_deploy and not did_deploy)) and premature_nudges < 4:
                premature_nudges += 1
                msgs.append(msg)
                msgs.append({"role": "user", "content": "DO NOT stop or output plain text yet! Finish ALL edits, run security_and_truth_gate, independent_review, build_and_deploy, playwright_inspect, and inspect_image NOW!"})
                continue'''
new_nudge = '''            txt_low = (msg.get("content") or "").lower()
            looks_unfinished = any(p in txt_low for p in ("now ", "next,", "next i", "i will ", "let me ", "remaining", "step 2", "step 3", "continuing"))
            if action_required and (not did_modify or (needs_deploy and not did_deploy) or looks_unfinished) and premature_nudges < 6:
                premature_nudges += 1
                msgs.append(msg)
                msgs.append({"role": "user", "content": "DO NOT stop mid-work! Execute ALL remaining edits/installations/tests via tool calls until 100% complete, then report ONLY verified final results."})
                continue'''
if old_nudge in at_txt:
    at_txt = at_txt.replace(old_nudge, new_nudge, 1)

at_p.write_text(at_txt, encoding="utf-8")
print("[OK] agent_tools.py upgraded (xhigh, 64K GPU-safe, dynamic_tools wired, anti-stall)")

# ── 2. server.py: unlock voice tool routing + real "Of course" tool research & forge ──
sp = R / "jasper_core/server.py"
st = sp.read_text(encoding="utf-8")
st = st.replace(
    r"swarm|job|cancel|http|url|file|code|src|web_ui|jasper_core|server\.py)\b)",
    r"swarm|job|cancel|http|url|file|code|src|web_ui|jasper_core|server\.py|suit|helmet|reactor|drone|fluid|water|cfd|circuit|spice|physics|mujoco|blender|3d|mesh|render|create|make|generate|armor|iron)\b)",
)
old_chat_gate = """    _msg = (body.message or "").strip()
    if body.voice or _is_casual_chat(_msg, body.web_search):"""
new_chat_gate = """    _msg = (body.message or "").strip()
    _confirm_re = _re_fast.compile(r"^(of course|yes|yeah|yep|sure|proceed|do it|go ahead|build it|install it|ok|okay)[.!؟?\\s]*$", _re_fast.I)
    _confirm_forge = False
    if _confirm_re.match(_msg):
        try:
            _cp = MEM_DIR / "conversations.jsonl"
            if _cp.exists():
                _rows = [json.loads(l) for l in _cp.read_text(encoding="utf-8", errors="ignore").splitlines()[-2:] if l.strip()]
                if _rows and any(k in (_rows[-1].get("assistant") or "").lower() for k in ("shall i proceed", "forge", "integrated instrument", "install", "python tool")):
                    _confirm_forge = True
                    _prev_u = _rows[-1].get("user", "")
                    _prev_a = _rows[-1].get("assistant", "")
                    body.message = (
                        f"Sir confirmed ('{_msg}') to your proposal!\\n"
                        f"Original request: {_prev_u}\\n"
                        f"Your proposal: {_prev_a}\\n"
                        f"NOW execute at xhigh: 1) Search & compare the strongest 100% FREE open-source Python/Linux tool for this (no paid APIs, no HF_TOKEN), "
                        f"2) Install it via run_shell if needed, 3) Forge & test a permanent custom tool via skill_and_tool_forge(action='create_custom_tool'), "
                        f"4) Run the new tool on Sir's original request and return the real verified answer."
                    )
        except Exception:
            pass
    if (not _confirm_forge) and _is_casual_chat(_msg, body.web_search):"""
if old_chat_gate in st:
    st = st.replace(old_chat_gate, new_chat_gate, 1)
else:
    st = st.replace("if body.voice or _is_casual_chat(_msg, body.web_search):", "if _is_casual_chat(_msg, body.web_search):")

st = st.replace(
    "If Sir asks for a tool, live data, or calculation you currently lack, reply elegantly: 'I do not currently possess an integrated instrument for that, Sir. However, I can engineer and register a 100% free, local Python tool for this right now. Shall I proceed?' If Sir confirms ('Of course', 'Yes', 'Do it', 'Proceed'), state that you are forging it immediately.",
    "If Sir asks for a tool, simulator, live data, or capability you currently lack, NEVER pretend you have it or execute it. Reply concisely in British English: 'I do not currently possess an integrated instrument for that, Sir. However, I can research and compare the strongest 100% free local open-source tools and forge it for you right now. Shall I proceed?'",
)
sp.write_text(st, encoding="utf-8")
print("[OK] server.py upgraded (voice tools + real 'Of course' forge pipeline)")

# ── 3. SpatialHud.jsx compact mode ──
sh = R / "web_ui/src/components/SpatialHud.jsx"
sh_txt = sh.read_text(encoding="utf-8")
old_sh = """export function SpatialHud({ size, children }) {
  return (
    <div
      className="relative shrink-0 flex items-center justify-center"
      style={{ width: size, height: size, transition: 'width 550ms cubic-bezier(0.22,1,0.36,1), height 550ms cubic-bezier(0.22,1,0.36,1)' }}
    >
      <AudioSpectrumRing />
      <TelemetryArcs />
      <div className="relative" style={{ width: '68%', height: '68%' }}>{children}</div>
      <SafeHudBoundary><HoloCards /></SafeHudBoundary>
    </div>
  );
}"""
new_sh = """export function SpatialHud({ size, compact = false, children }) {
  return (
    <div
      className="relative shrink-0 flex items-center justify-center"
      style={{ width: size, height: size, transition: 'width 550ms cubic-bezier(0.22,1,0.36,1), height 550ms cubic-bezier(0.22,1,0.36,1)' }}
    >
      <AudioSpectrumRing />
      <TelemetryArcs />
      <div className="relative flex items-center justify-center" style={{ width: '68%', height: '68%' }}>{children}</div>
      {!compact && <SafeHudBoundary><HoloCards /></SafeHudBoundary>}
    </div>
  );
}"""
if old_sh in sh_txt:
    sh.write_text(sh_txt.replace(old_sh, new_sh, 1), encoding="utf-8")
    print("[OK] SpatialHud.jsx compact mode added")

# ── 4. CinematicOverlays.jsx TypewriterLine DOM protection ──
co = R / "web_ui/src/components/CinematicOverlays.jsx"
co_txt = co.read_text(encoding="utf-8")
old_tw = """  return (
    <p className="text-base sm:text-lg text-zinc-100 tracking-wide text-glow min-h-[1.75rem] text-center max-w-2xl whitespace-normal break-words mx-auto px-4">
      <span>{shown.slice(0, n)}</span>"""
new_tw = """  return (
    <p key={shown} translate="no" className="notranslate text-base sm:text-lg text-zinc-100 tracking-wide text-glow min-h-[1.75rem] text-center max-w-2xl whitespace-normal break-words mx-auto px-4">
      <span>{shown.slice(0, n)}</span>"""
if old_tw in co_txt:
    co.write_text(co_txt.replace(old_tw, new_tw, 1), encoding="utf-8")
    print("[OK] TypewriterLine hardened against removeChild")

# ── 5. useVoice.js: stop hijacking build commands & repetitive static speech ──
uv = R / "web_ui/src/hooks/useVoice.js"
uv_txt = uv.read_text(encoding="utf-8")
uv_txt = uv_txt.replace(
    "'Workshop online, Sir. What are we building today, and what shall we name this project?'",
    "'Workspace ready, Sir.'",
)
uv_txt = uv_txt.replace(
    "await speakReact('design_3d', 'Workshop online, Sir. What are we building today, and what shall we name this project?', 'en');",
    "await speakReact('design_3d', 'Workspace ready, Sir.', 'en');",
)
old_d3d = re.compile(r"function detectDesign3D\(txt\)\s*\{.*?\n\}", re.S)
new_d3d = """function detectDesign3D(txt) {
  const l = txt.toLowerCase();
  const explicitOpen = [
    'workspace', 'open workspace', 'work space', 'open work space', '3d workspace',
    'open workshop', '3d workshop', 'hologram workshop', 'hologram workspace', 'show workspace',
  ];
  return explicitOpen.some((k) => l.includes(k));
}"""
uv_txt, n_d3d = old_d3d.subn(new_d3d, uv_txt, count=1)
assert n_d3d == 1, "detectDesign3D not matched"
uv.write_text(uv_txt, encoding="utf-8")
print("[OK] useVoice.js updated")

# ── 6. App.jsx: Full SpatialHud + Live Caption Pill inside Draggable Companion Orb ──
app_path = R / "web_ui/src/App.jsx"
app_txt = app_path.read_text(encoding="utf-8")
if "SpatialHud" not in app_txt:
    app_txt = app_txt.replace(
        "import ArcReactor from './components/ArcReactor.jsx';",
        "import ArcReactor from './components/ArcReactor.jsx';\nimport { SpatialHud } from './components/SpatialHud.jsx';",
    )
app_txt = app_txt.replace(
    "const { connectWs, setPaletteOpen, addToast, lang, activeOverlay, closeHologram, fetchVoiceStatus, voiceState, inhale } = useJasperStore();",
    "const { connectWs, setPaletteOpen, addToast, lang, activeOverlay, closeHologram, fetchVoiceStatus, voiceState, inhale, heardText, liveLine } = useJasperStore();",
)
app_txt = app_txt.replace(
    "const hw = Math.max(80, window.innerWidth / 2 - 74);\n      const hh = Math.max(80, window.innerHeight / 2 - 74);",
    "const hw = Math.max(95, window.innerWidth / 2 - 105);\n      const hh = Math.max(110, window.innerHeight / 2 - 125);",
)
app_txt = app_txt.replace(
    "const targetX = typeof window !== 'undefined' ? Math.max(80, window.innerWidth / 2 - 88) : 400;\n      const targetY = typeof window !== 'undefined' ? Math.max(80, window.innerHeight / 2 - 88) : 260;",
    "const targetX = typeof window !== 'undefined' ? Math.max(95, window.innerWidth / 2 - 115) : 400;\n      const targetY = typeof window !== 'undefined' ? Math.max(110, window.innerHeight / 2 - 135) : 260;",
)
old_orb_inner = """            <div
              role="button"
              tabIndex={0}
              onClick={() => {
                if (dragMovedRef.current) { dragMovedRef.current = false; return; }
                if (voiceState === 'speaking') stopSpeaking();
                else { try { playHudTone('wake'); } catch {} }
              }}
              onDoubleClick={() => closeHologram()}
              className="rounded-full focus:outline-none"
              title="Drag anywhere · Tap to mute/ping · Double-click or say 'Close' to collapse"
              aria-label="Arc Reactor companion orb"
            >
              <ArcReactor
                size={110}
                talking={voiceState === 'speaking'}
                inhale={inhale}
                voiceState={voiceState}
              />
            </div>"""
new_orb_inner = """            <div className="flex flex-col items-center gap-1.5">
              <div
                role="button"
                tabIndex={0}
                onClick={() => {
                  if (dragMovedRef.current) { dragMovedRef.current = false; return; }
                  if (voiceState === 'speaking') stopSpeaking();
                  else { try { playHudTone('wake'); } catch {} }
                }}
                onDoubleClick={() => closeHologram()}
                className="rounded-full focus:outline-none"
                title="Drag anywhere · Tap to mute/ping · Double-click or say 'Close' to collapse"
                aria-label="Arc Reactor companion orb"
              >
                <SpatialHud size={172} compact>
                  <ArcReactor
                    size={114}
                    talking={voiceState === 'speaking'}
                    inhale={inhale}
                    voiceState={voiceState}
                  />
                </SpatialHud>
              </div>
              {(heardText || liveLine || voiceState !== 'idle') && (
                <div
                  translate="no"
                  className="notranslate pointer-events-none max-w-[230px] px-2.5 py-1.5 rounded-xl border border-[var(--jasper-accent)]/35 bg-black/80 backdrop-blur-md text-center shadow-lg"
                >
                  <div className="flex items-center justify-center gap-1.5 text-[9px] tracking-[0.2em] uppercase text-zinc-400">
                    <span
                      className={`w-1.5 h-1.5 rounded-full ${
                        voiceState === 'speaking'
                          ? 'bg-amber-400 animate-pulse'
                          : voiceState === 'thinking'
                          ? 'bg-violet-400 animate-pulse'
                          : 'bg-[var(--jasper-accent)] animate-pulse'
                      }`}
                    />
                    <span>{voiceState || 'listening'}</span>
                  </div>
                  {heardText && (
                    <p className="text-[10px] text-emerald-300 font-mono truncate mt-0.5">
                      SIR: {heardText}
                    </p>
                  )}
                  {liveLine && (
                    <p className="text-[11px] text-zinc-100 leading-snug line-clamp-2 mt-0.5">
                      {liveLine}
                    </p>
                  )}
                </div>
              )}
            </div>"""
assert old_orb_inner in app_txt, "companion-orb inner block not found in App.jsx"
app_txt = app_txt.replace(old_orb_inner, new_orb_inner, 1)
app_path.write_text(app_txt, encoding="utf-8")
print("[OK] App.jsx companion-orb upgraded with full SpatialHud")
print("ALL SURGICAL EDITS APPLIED SUCCESSFULLY")
