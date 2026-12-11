import os, sys, json, inspect, subprocess, importlib.util

BASE_DIR = "/kaggle/working/jasper"
CUSTOM_TOOLS_DIR = f"{BASE_DIR}/tools_custom"
REGISTRY_FILE = f"{CUSTOM_TOOLS_DIR}/registry.json"
os.makedirs(CUSTOM_TOOLS_DIR, exist_ok=True)

def _py_to_json_type(ann):
    if ann in (int, "int"): return "integer"
    if ann in (float, "float"): return "number"
    if ann in (bool, "bool"): return "boolean"
    return "string"

def _build_schema(fn, name: str, description: str) -> dict:
    sig = inspect.signature(fn)
    props, req = {}, []
    for pname, param in sig.parameters.items():
        props[pname] = {"type": _py_to_json_type(param.annotation)}
        if param.default is inspect.Parameter.empty:
            req.append(pname)
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description or (fn.__doc__ or f"Custom tool {name}").strip(),
            "parameters": {"type": "object", "properties": props, "required": req}
        }
    }

def _register_into_runtime(tool_name: str, file_path: str, description: str, tools_schema: list, tool_map: dict):
    spec = importlib.util.spec_from_file_location(f"custom_{tool_name}", file_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fn = getattr(mod, tool_name)
    schema = _build_schema(fn, tool_name, description)
    tools_schema[:] = [t for t in tools_schema if t["function"]["name"] != tool_name]
    tools_schema.append(schema)
    tool_map[tool_name] = fn
    return fn

def load_all_custom_tools(tools_schema: list, tool_map: dict) -> int:
    if not os.path.exists(REGISTRY_FILE):
        return 0
    reg = json.load(open(REGISTRY_FILE, "r", encoding="utf-8"))
    loaded = 0
    for name, info in reg.items():
        fp = info.get("file", "")
        if os.path.exists(fp):
            try:
                _register_into_runtime(name, fp, info.get("description", ""), tools_schema, tool_map)
                loaded += 1
            except Exception as e:
                print(f"⚠️ تعذر تحميل الأداة المخصصة {name}: {e}")
    return loaded

def list_custom_tools() -> str:
    if not os.path.exists(REGISTRY_FILE):
        return "لا توجد أدوات مخصصة مسجلة بعد."
    return open(REGISTRY_FILE, "r", encoding="utf-8").read()

def make_create_tool_fn(tools_schema: list, tool_map: dict):
    def create_and_register_tool(tool_name: str, python_code: str, description: str, test_code: str) -> str:
        """
        يبني أداة بايثون جديدة، يختبرها فعلياً بـ test_code، ولو نجحت يركّبها فوراً داخل أدوات JASPER (TOOLS_SCHEMA)!
        يجب أن يحتوي python_code على دالة بنفس اسم tool_name.
        """
        if not tool_name.isidentifier():
            return "ERROR: اسم الأداة لازم يكون اسم دالة بايثون صحيح بدون مسافات."
        fp = f"{CUSTOM_TOOLS_DIR}/{tool_name}.py"
        open(fp, "w", encoding="utf-8").write(python_code)

        # اختبار الأداة في بيئة معزولة قبل تركيبها
        runner = f"import sys\nsys.path.insert(0, {CUSTOM_TOOLS_DIR!r})\nfrom {tool_name} import {tool_name}\n{test_code}\nprint('TOOL_TEST_OK')"
        res = subprocess.run(["python3", "-c", runner], capture_output=True, text=True, timeout=30)
        if res.returncode != 0 or "TOOL_TEST_OK" not in res.stdout:
            os.remove(fp)
            return f"❌ فشل اختبار الأداة الجديدة وتم رفضها:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"

        try:
            _register_into_runtime(tool_name, fp, description, tools_schema, tool_map)
        except Exception as e:
            os.remove(fp)
            return f"❌ فشل تركيب الأداة: {e}"

        reg = json.load(open(REGISTRY_FILE, "r", encoding="utf-8")) if os.path.exists(REGISTRY_FILE) else {}
        reg[tool_name] = {"file": fp, "description": description}
        json.dump(reg, open(REGISTRY_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"🔧✨ [Self-Tooling]: تم بناء واختبار وتركيب أداة '{tool_name}' داخل JASPER فوراً!")
        return f"✅ تم بناء واختبار وتركيب الأداة '{tool_name}' بنجاح! تقدر تستخدمها دلوقتي حالاً."
    return create_and_register_tool
