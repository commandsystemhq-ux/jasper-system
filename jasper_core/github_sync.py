import os, subprocess
from kaggle_secrets import UserSecretsClient

GITHUB_USER = "commandsystemhq-ux"
GITHUB_REPO = "jasper-system"
BASE_DIR = "/kaggle/working/jasper"

def _run(cmd, cwd=BASE_DIR, token=""):
    res = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
    out = (res.stdout + "\n" + res.stderr).replace(token, "***")
    return res.returncode, out

def load_from_github():
    """استرجاع كل ملفات وذاكرة JASPER عند فتح جلسة Kaggle جديدة"""
    token = UserSecretsClient().get_secret("GITHUB_TOKEN").strip()
    auth_url = f"https://{GITHUB_USER}:{token}@github.com/{GITHUB_USER}/{GITHUB_REPO}.git"
    clean_url = f"https://github.com/{GITHUB_USER}/{GITHUB_REPO}.git"
    if not os.path.exists(f"{BASE_DIR}/.git"):
        code, out = _run(f'git clone "{auth_url}" "{BASE_DIR}"', cwd="/kaggle/working", token=token)
    else:
        _run(f'git remote set-url origin "{auth_url}"', token=token)
        code, out = _run("git pull origin main", token=token)
    if os.path.exists(f"{BASE_DIR}/.git"):
        _run(f'git remote set-url origin "{clean_url}"', token=token)
    print("✅ تم استرجاع ملفات وذاكرة JASPER من GitHub!" if code == 0 else f"❌ خطأ: {out}")
