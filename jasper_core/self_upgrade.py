import os, subprocess

BASE_DIR = "/kaggle/working/jasper"

def _git(cmd):
    return subprocess.run(cmd, shell=True, cwd=BASE_DIR, capture_output=True, text=True)

def start_upgrade_branch(branch_name: str) -> str:
    """فتح فرع Git جديد للتطوير الذاتي بأمان"""
    _git("git add . && git commit -m 'Auto-checkpoint before self-upgrade'")
    clean_name = "self-upgrade/" + "".join(c if c.isalnum() or c in "-_" else "-" for c in branch_name)
    r = _git(f"git checkout -b {clean_name}")
    if r.returncode != 0:
        return f"ERROR creating branch: {r.stderr}"
    return f"✅ تم فتح فرع التطوير الآمن: {clean_name}"

def verify_or_rollback(test_cmd: str = "python3 -m py_compile jasper_core/jasper_v2.py") -> str:
    """تشغيل الاختبارات: لو فشلت يعمل Rollback فوراً، ولو نجحت يعرض الـ Diff لطلب موافقة يوسف"""
    branch = _git("git rev-parse --abbrev-ref HEAD").stdout.strip()
    if branch == "main":
        return "ERROR: ممنوع التعديل على main مباشرة! افتح فرع الأول بـ start_upgrade_branch."
    res = subprocess.run(test_cmd, shell=True, cwd=BASE_DIR, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        _git("git checkout -- jasper_core/")
        _git("git checkout main")
        _git(f"git branch -D {branch}")
        return f"❌ الاختبار فشل! تم عمل ROLLBACK فوري ومسح الفرع {branch}.\nالخطأ:\n{res.stdout}\n{res.stderr}"
    _git("git add jasper_core/")
    diff = _git("git diff --cached --stat").stdout.strip()
    return f"✅ الاختبارات نجحت على الفرع {branch}!\nالتغييرات:\n{diff}\nفي انتظار موافقة يوسف (approve_upgrade) للدمج في main."

def approve_upgrade(branch_name: str = "") -> str:
    """دمج التطوير في main بعد موافقة يوسف"""
    if not branch_name:
        branch_name = _git("git rev-parse --abbrev-ref HEAD").stdout.strip()
    if branch_name == "main":
        return "إنت بالفعل على main!"
    _git("git add jasper_core/ && git commit -m 'Self-upgrade approved by Youssef'")
    _git("git checkout main")
    r = _git(f"git merge {branch_name}")
    if r.returncode != 0:
        return f"ERROR merging: {r.stderr}"
    _git(f"git branch -d {branch_name}")
    return f"🎉 تم دمج التطوير {branch_name} في main بنجاح!"
