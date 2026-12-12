import os, ast, json

BASE_DIR = "/kaggle/working/jasper"

def build_project_graph(root_dir: str = BASE_DIR) -> dict:
    """يبني خريطة كاملة للملفات: الدوال، الكلاسات، الاعتماديات، ومن يستدعي من"""
    nodes = {}
    skip = {".git", "__pycache__", "cache", ".pytest_cache", ".ruff_cache"}

    for root, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d not in skip]
        for fn in files:
            if not fn.endswith(".py"):
                continue
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, root_dir).replace("\\", "/")
            try:
                src = open(fp, "r", encoding="utf-8", errors="ignore").read()
                tree = ast.parse(src)
            except Exception as e:
                nodes[rel] = {"imports": [], "classes": [], "functions": [], "parse_error": str(e)}
                continue

            imports, classes, funcs = set(), [], []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module)
                elif isinstance(node, ast.ClassDef):
                    classes.append(node.name)
                elif isinstance(node, ast.FunctionDef):
                    if not node.name.startswith("_"):
                        funcs.append(node.name)

            nodes[rel] = {
                "imports": sorted(imports),
                "classes": classes[:20],
                "functions": funcs[:30],
                "lines": len(src.splitlines()),
                "imported_by": []
            }

    # حساب العلاقة العكسية: مين بيستدعي الملف ده؟
    for rel, info in nodes.items():
        mod_short = os.path.splitext(os.path.basename(rel))[0]
        mod_dot = os.path.splitext(rel)[0].replace("/", ".")
        for other_rel, other_info in nodes.items():
            if other_rel == rel:
                continue
            for imp in other_info["imports"]:
                if imp == mod_dot or imp.endswith("." + mod_short) or imp == mod_short:
                    info["imported_by"].append(other_rel)
                    break
    return nodes

def get_project_graph(focus_file: str = "") -> str:
    """أداة لـ JASPER لفهم علاقات الملفات ببعض قبل تعديل أي كود"""
    print(f"🕸️ [فحص خريطة علاقات المشروع]: {focus_file or 'المشروع كله'}")
    nodes = build_project_graph()
    if focus_file:
        matches = {k: v for k, v in nodes.items() if focus_file.lower() in k.lower()}
        return json.dumps(matches or {"message": "لم يتم العثور على الملف"}, ensure_ascii=False, indent=2)
    summary = {
        k: {"lines": v.get("lines", 0), "functions_count": len(v["functions"]),
            "internal_deps": [i for i in v["imports"] if "jasper_core" in i or i in [os.path.splitext(os.path.basename(x))[0] for x in nodes]],
            "imported_by": v.get("imported_by", [])}
        for k, v in sorted(nodes.items())
    }
    return json.dumps({"total_py_files": len(nodes), "graph": summary}, ensure_ascii=False, indent=2)
