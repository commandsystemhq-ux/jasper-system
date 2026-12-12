import sys
import re, json, subprocess

def generate_security_matrix(sql_schema: str) -> dict:
    """مصفوفة الاختبارات الأمنية: لكل جدول × كل دور × كل عملية × عزل الشركات"""
    tables = re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z0-9_]+)", sql_schema, re.I)
    roles = ["anonymous", "authenticated_user", "tenant_admin", "superadmin"]
    operations = ["SELECT", "INSERT", "UPDATE", "DELETE"]
    matrix = []

    for tbl in tables:
        for r in roles:
            for op in operations:
                allow = False
                rule = "DENY_BY_DEFAULT"
                if r == "superadmin":
                    allow, rule = True, "ALLOW_SUPERADMIN"
                elif r == "tenant_admin":
                    allow = True
                    rule = "ALLOW_IF_ORG_EQUALS (WHERE org_id = current_setting('app.current_org'))"
                elif r == "authenticated_user":
                    if op in ["SELECT", "INSERT"]:
                        allow = True
                        rule = "ALLOW_OWN_RECORDS (WHERE user_id = auth.uid() AND org_id = current_org())"

                matrix.append({
                    "table": tbl,
                    "role": r,
                    "operation": op,
                    "expected_decision": "ALLOW" if allow else "DENY",
                    "rls_policy_rule": rule,
                    "cross_tenant_test": "BLOCKED (cross-org read/write raises 403/EmptySet)"
                })

    return {
        "status": "SECURE_MATRIX_GENERATED",
        "tables_count": len(tables),
        "total_test_cases": len(matrix),
        "matrix_sample": matrix[:8]
    }

def run_dependency_security_audit() -> str:
    """الطبقة 3: فحص ثغرات التبعيات والمكتبات بـ pip-audit"""
    print("🔍 [فحص ثغرات المكتبات بـ pip-audit]...")
    res = subprocess.run([sys.executable, "-m", "pip_audit", "--format", "json"], capture_output=True, text=True)
    if res.returncode == 0:
        return "✅ كل المكتبات المثبتة سليمة 100% ولا توجد ثغرات معروفة (Vulnerabilities: 0)!"
    try:
        data = json.loads(res.stdout)
        return json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        return res.stdout or res.stderr or "فحص التبعيات اكتمل."
