import os,json,subprocess,requests
from pathlib import Path
ROOT=Path("/home/ubuntu/jasper").resolve()
TOOLS=[
 {"type":"function","function":{"name":"list_files","description":"List files in folder e.g. web_ui/src or jasper_core","parameters":{"type":"object","properties":{"subdir":{"type":"string"}}}}},
 {"type":"function","function":{"name":"read_file","description":"Read file lines in ~/jasper","parameters":{"type":"object","properties":{"path":{"type":"string"},"start":{"type":"integer"},"end":{"type":"integer"}},"required":["path"]}}},
 {"type":"function","function":{"name":"patch_file","description":"Replace exact old_text with new_text in a file","parameters":{"type":"object","properties":{"path":{"type":"string"},"old_text":{"type":"string"},"new_text":{"type":"string"}},"required":["path","old_text","new_text"]}}},
 {"type":"function","function":{"name":"write_file","description":"Create or overwrite a file in ~/jasper","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"run_shell","description":"Run shell command in ~/jasper","parameters":{"type":"object","properties":{"cmd":{"type":"string"}},"required":["cmd"]}}},
 {"type":"function","function":{"name":"build_and_deploy","description":"Run npm run build in web_ui; if OK, git commit and push to main","parameters":{"type":"object","properties":{"commit_message":{"type":"string"}},"required":["commit_message"]}}}
]
def _p(rel):
 p=(ROOT/(rel or "").lstrip("/")).resolve()
 if (ROOT not in p.parents and p!=ROOT) or ".git" in p.parts or ".venv" in p.parts: raise ValueError("Protected path")
 return p
def exec_tool(name,args):
 try:
  if name=="list_files":
   out=[]
   for rd,ds,fs in os.walk(_p(args.get("subdir","web_ui/src"))):
    ds[:]=[d for d in ds if d not in("node_modules",".git",".venv","dist","__pycache__")]
    for f in sorted(fs): out.append(str(Path(rd,f).relative_to(ROOT)))
    if len(out)>100: break
   return "\n".join(out[:100]) or "Empty"
  if name=="read_file":
   ls=_p(args["path"]).read_text(encoding="utf-8",errors="ignore").splitlines()
   s=max(1,int(args.get("start",1)))-1; e=min(len(ls),int(args.get("end",s+140)))
   return "\n".join(f"{i+1}: {ls[i]}" for i in range(s,e))
  if name=="patch_file":
   p=_p(args["path"]); t=p.read_text(encoding="utf-8")
   if args["old_text"] not in t: return f"ERROR: old_text not found in {args['path']}"
   p.write_text(t.replace(args["old_text"],args["new_text"],1),encoding="utf-8"); return f"PATCHED OK: {args['path']}"
  if name=="write_file":
   p=_p(args["path"]); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(args["content"],encoding="utf-8"); return f"WRITTEN OK: {args['path']}"
  if name=="run_shell":
   r=subprocess.run(args["cmd"],shell=True,cwd=str(ROOT),capture_output=True,text=True,timeout=60); return f"EXIT={r.returncode}\n{(r.stdout+r.stderr)[-1800:]}"
  if name=="build_and_deploy":
   b=subprocess.run("npm run build",shell=True,cwd=str(ROOT/"web_ui"),capture_output=True,text=True,timeout=90)
   if b.returncode!=0: return f"BUILD FAILED:\n{(b.stdout+b.stderr)[-1500:]}"
   m=args.get("commit_message","Auto-update by JASPER").replace('"',"'")
   g=subprocess.run(f'git add web_ui/ jasper_core/ && (git diff --cached --quiet || git commit -m "{m}") && git push origin main',shell=True,cwd=str(ROOT),capture_output=True,text=True,timeout=60)
   return f"DEPLOYED EXIT={g.returncode}:\n{(b.stdout[-300:]+chr(10)+g.stdout+g.stderr)[-1200:]}"
  return f"Unknown tool: {name}"
 except Exception as ex: return f"TOOL ERROR: {ex}"
def run_agent_chat(model,sys_msg,user_msg):
 msgs=[{"role":"system","content":sys_msg+"\nYou have real tools to inspect files, edit web_ui/src/ or jasper_core/, run shell cmds, and build_and_deploy to GitHub main. Always read before patching, then build_and_deploy if website code changed. Never fake tool results."},{"role":"user","content":user_msg}]
 steps=[]
 for _ in range(8):
  msg=requests.post("http://127.0.0.1:11434/api/chat",json={"model":model,"messages":msgs,"tools":TOOLS,"stream":False,"think":False},timeout=120).json().get("message",{})
  tcs=msg.get("tool_calls") or []
  if not tcs: return msg.get("content",""),steps
  msgs.append(msg)
  for tc in tcs:
   fn=tc.get("function",{}); tn=fn.get("name",""); ta=fn.get("arguments",{})
   if isinstance(ta,str):
    try: ta=json.loads(ta)
    except Exception: ta={}
   res=exec_tool(tn,ta); steps.append({"tool":tn,"args":ta,"result":res[:260]}); msgs.append({"role":"tool","content":res})
 return "Done.",steps
