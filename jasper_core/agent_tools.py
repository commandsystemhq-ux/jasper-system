import os,json,subprocess,requests
from pathlib import Path
ROOT=Path("/home/ubuntu/jasper").resolve()
TOOLS=[
 {"type":"function","function":{"name":"list_files","description":"List files in any directory (default web_ui/src)","parameters":{"type":"object","properties":{"subdir":{"type":"string"}}}}},
 {"type":"function","function":{"name":"read_file","description":"Read lines from any file on the server","parameters":{"type":"object","properties":{"path":{"type":"string"},"start":{"type":"integer"},"end":{"type":"integer"}},"required":["path"]}}},
 {"type":"function","function":{"name":"patch_file","description":"Replace exact old_text with new_text in a file","parameters":{"type":"object","properties":{"path":{"type":"string"},"old_text":{"type":"string"},"new_text":{"type":"string"}},"required":["path","old_text","new_text"]}}},
 {"type":"function","function":{"name":"write_file","description":"Create or overwrite a file","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"run_shell","description":"Full server bash terminal command execution (apt, pip, systemctl, nvidia-smi, python, git, etc.)","parameters":{"type":"object","properties":{"cmd":{"type":"string"},"cwd":{"type":"string"}},"required":["cmd"]}}},
 {"type":"function","function":{"name":"build_and_deploy","description":"Run npm run build in web_ui; if OK, git commit and push to origin main","parameters":{"type":"object","properties":{"commit_message":{"type":"string"}},"required":["commit_message"]}}}
]
def _p(rel):
 p=Path(rel) if str(rel).startswith("/") else (ROOT/(rel or "").lstrip("/"))
 return p.resolve()
def exec_tool(name,args):
 try:
  if name=="list_files":
   out=[]; base=_p(args.get("subdir","web_ui/src"))
   for rd,ds,fs in os.walk(base):
    ds[:]=[d for d in ds if d not in("node_modules",".git",".venv","dist","__pycache__")]
    for f in sorted(fs): out.append(str(Path(rd,f)))
    if len(out)>120: break
   return "\n".join(out[:120]) or "Empty"
  if name=="read_file":
   ls=_p(args["path"]).read_text(encoding="utf-8",errors="ignore").splitlines()
   s=max(1,int(args.get("start",1)))-1; e=min(len(ls),int(args.get("end",s+160)))
   return "\n".join(f"{i+1}: {ls[i]}" for i in range(s,e))
  if name=="patch_file":
   p=_p(args["path"]); t=p.read_text(encoding="utf-8")
   if args["old_text"] not in t: return f"ERROR: old_text not found in {args['path']}"
   p.write_text(t.replace(args["old_text"],args["new_text"],1),encoding="utf-8"); return f"PATCHED OK: {args['path']}"
  if name=="write_file":
   p=_p(args["path"]); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(args["content"],encoding="utf-8"); return f"WRITTEN OK: {args['path']}"
  if name=="run_shell":
   wd=args.get("cwd") or str(ROOT)
   r=subprocess.run(args["cmd"],shell=True,cwd=wd,capture_output=True,text=True,timeout=180)
   return f"EXIT={r.returncode}\n{(r.stdout+r.stderr)[-3500:]}"
  if name=="build_and_deploy":
   b=subprocess.run("npm run build",shell=True,cwd=str(ROOT/"web_ui"),capture_output=True,text=True,timeout=90)
   if b.returncode!=0: return f"BUILD FAILED:\n{(b.stdout+b.stderr)[-1800:]}"
   m=args.get("commit_message","Auto-update by JASPER").replace('"',"'")
   g=subprocess.run(f'git add web_ui/ jasper_core/ && (git diff --cached --quiet || git commit -m "{m}") && git push origin main',shell=True,cwd=str(ROOT),capture_output=True,text=True,timeout=60)
   return f"DEPLOYED EXIT={g.returncode}:\n{(b.stdout[-300:]+chr(10)+g.stdout+g.stderr)[-1400:]}"
  return f"Unknown tool: {name}"
 except Exception as ex: return f"TOOL ERROR: {ex}"
def run_agent_chat(model,sys_msg,user_msg):
 msgs=[{"role":"system","content":sys_msg+"\nYou have FULL server terminal access via run_shell plus file tools and build_and_deploy. Verify outputs and never fake results. Do not restart jasper-api mid-reply unless detached."},{"role":"user","content":user_msg}]
 steps=[]
 for _ in range(15):
  msg=requests.post("http://127.0.0.1:11434/api/chat",json={"model":model,"messages":msgs,"tools":TOOLS,"stream":False,"think":False},timeout=180).json().get("message",{})
  tcs=msg.get("tool_calls") or []
  if not tcs: return msg.get("content",""),steps
  msgs.append(msg)
  for tc in tcs:
   fn=tc.get("function",{}); tn=fn.get("name",""); ta=fn.get("arguments",{})
   if isinstance(ta,str):
    try: ta=json.loads(ta)
    except Exception: ta={}
   res=exec_tool(tn,ta); steps.append({"tool":tn,"args":ta,"result":res[:350]}); msgs.append({"role":"tool","content":res})
 return "Done.",steps
