import os, json, shutil
from datetime import datetime
import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

WORKSPACE = "/kaggle/working/jasper/workspace"
ASM_DIR = f"{WORKSPACE}/assembly"
HISTORY_DIR = f"{ASM_DIR}/history"
STATE_FILE = f"{ASM_DIR}/current_params.json"
os.makedirs(ASM_DIR, exist_ok=True)
os.makedirs(HISTORY_DIR, exist_ok=True)

DEFAULT_PARAMS = {
    "base_l": 80.0,
    "base_w": 60.0,
    "base_t": 6.0,
    "wall_t": 6.0,
    "wall_h": 50.0,
    "gusset_len": 24.0,
    "gusset_t": 6.0,
    "motor_r": 14.0,
    "torque_nm": 60.0,
}

def _cyl_z(x, y, r, z0, z1):
    return cq.Workplane("XY").center(x, y).circle(r).extrude(z1 - z0).translate((0, 0, z0))

def _cyl_x(y, z, r, x0, x1):
    return cq.Workplane("YZ").center(y, z).circle(r).extrude(x1 - x0).translate((x0, 0, 0))

def _get_versions():
    if not os.path.exists(HISTORY_DIR):
        return []
    vs = [d for d in os.listdir(HISTORY_DIR) if d.startswith("v") and d[1:].isdigit()]
    return sorted(vs, key=lambda x: int(x[1:]))

def build_parametric_assembly(params: dict = None, note: str = "Manual/Voice CAD update", save_snapshot: bool = True) -> dict:
    p = {**DEFAULT_PARAMS, **(params or {})}
    base_l, base_w, base_t = float(p["base_l"]), float(p["base_w"]), float(p["base_t"])
    wall_t, wall_h = float(p["wall_t"]), float(p["wall_h"])
    g_len, g_t = float(p["gusset_len"]), float(p["gusset_t"])
    motor_r, torque = float(p["motor_r"]), float(p["torque_nm"])

    # 1. القاعدة السفلية
    base = cq.Workplane("XY").box(base_l, base_w, base_t, centered=(False, False, False))
    m4_pts = [(15.0, 12.0), (15.0, base_w - 12.0), (base_l - 15.0, 12.0), (base_l - 15.0, base_w - 12.0)]
    for hx, hy in m4_pts:
        base = base.cut(_cyl_z(hx, hy, 2.25, -1, base_t + 1))

    # 2. الجدار الرأسي
    cy, cz = base_w / 2.0, base_t + wall_h / 2.0
    wall = cq.Workplane("XY").box(wall_t, base_w, wall_h, centered=(False, False, False)).translate((0, 0, base_t))
    bore_r = max(6.0, min(motor_r * 0.72, 16.0))
    wall = wall.cut(_cyl_x(cy, cz, bore_r, -1, wall_t + 1))
    for hy, hz in [(cy + 15, cz), (cy - 15, cz), (cy, cz + 15), (cy, cz - 15)]:
        wall = wall.cut(_cyl_x(hy, hz, 1.6, -1, wall_t + 1))

    # 3. ضلع التقوية
    gusset = (
        cq.Workplane("XZ").moveTo(wall_t, base_t)
        .lineTo(wall_t + g_len, base_t).lineTo(wall_t, base_t + g_len).close()
        .extrude(g_t).translate((0, cy + g_t / 2.0, 0))
    )

    # 4. قلب الموتور والمحور
    motor = _cyl_x(cy, cz, motor_r, -28, 0).union(_cyl_x(cy, cz, bore_r * 0.4, 0, wall_t + 12))

    # 5. المسامير الـ 4
    bolts = None
    for hx, hy in m4_pts:
        b = _cyl_z(hx, hy, 3.6, base_t, base_t + 3.5).union(_cyl_z(hx, hy, 2.1, -2, base_t))
        bolts = b if bolts is None else bolts.union(b)

    specs = [
        ("base_plate",    "القاعدة السفلية",   base,   2.70, "Aluminum 6061-T6", [0, -22, 0],  0x00aaff, True),
        ("vertical_wall", "الجدار الرأسي",     wall,   2.70, "Aluminum 6061-T6", [-22, 0, 0],  0x00d4ff, True),
        ("gusset_rib",    "ضلع التقوية",       gusset, 2.70, "Aluminum 6061-T6", [18, 12, 0],  0x00ffaa, True),
        ("motor_core",    "الموتور والمحور",   motor,  7.85, "Steel & Copper",   [-38, 0, 0],  0xffaa00, False),
        ("bolts_m4",      "مسامير التثبيت M4", bolts,  7.85, "Stainless Steel",  [0, 22, 0],   0xdde6f0, False),
    ]

    parts_meta = []
    total_mass = 0.0
    com_weighted = [0.0, 0.0, 0.0]

    for pid, label, solid, density, mat_name, exp_vec, col, is_shell in specs:
        stl_path = f"{ASM_DIR}/{pid}.stl"
        solid.export(stl_path, tolerance=0.08, angularTolerance=0.15)
        sh = solid.val()
        vol_cm3 = round(sh.Volume() / 1000.0, 2)
        mass_g = round(vol_cm3 * density, 2)
        total_mass += mass_g
        try:
            c = sh.CenterOfMass()
        except Exception:
            c = sh.Center()
        com_weighted[0] += c.x * mass_g
        com_weighted[1] += c.y * mass_g
        com_weighted[2] += c.z * mass_g
        parts_meta.append({
            "id": pid, "label": label, "file": f"/api/part/{pid}.stl",
            "volume_cm3": vol_cm3, "mass_g": mass_g, "material": mat_name,
            "explode": exp_vec, "color": col, "is_shell": is_shell
        })

    # حساب مركز الجاذبية الحقيقي (CoM) ومعامل الأمان عند جذر المفصل
    com = [round(x / max(total_mass, 1e-6), 2) for x in com_weighted]
    eff_t_mm = wall_t + (g_t * (g_len / wall_h) * 0.65)
    section_mod = (base_w * (eff_t_mm ** 2)) / 6.0  # mm^3
    stress_mpa = round((torque * 1000.0) / max(section_mod, 1.0), 2)
    safety_factor = round(276.0 / max(stress_mpa, 0.1), 2)
    weakness_msg = (
        f"تحذير: جذر المفصل يتحمل إجهاد {stress_mpa} MPa ومعامل أمان {safety_factor}x فقط!"
        if safety_factor < 2.5 else
        f"أمان ممتاز: الإجهاد الأقصى عند الزاوية {stress_mpa} MPa (معامل أمان {safety_factor}x)."
    )

    state = {
        "params": p, "parts": parts_meta,
        "total_mass_g": round(total_mass, 2),
        "center_of_mass_mm": com,
        "stress_mpa": stress_mpa,
        "safety_factor": safety_factor,
        "weakness_msg": weakness_msg,
        "updated_at": datetime.now().isoformat(),
        "note": note,
    }
    json.dump(parts_meta, open(f"{ASM_DIR}/parts_meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(state, open(STATE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    generate_2d_blueprint(state)

    if save_snapshot:
        vs = _get_versions()
        next_v = f"v{(int(vs[-1][1:]) + 1) if vs else 1}"
        vdir = f"{HISTORY_DIR}/{next_v}"
        os.makedirs(vdir, exist_ok=True)
        for fn in os.listdir(ASM_DIR):
            if fn.endswith(".stl") or fn.endswith(".json"):
                shutil.copy2(f"{ASM_DIR}/{fn}", f"{vdir}/{fn}")
        state["version"] = next_v
        json.dump(state, open(STATE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return state

def list_cad_versions() -> list:
    out = []
    for v in _get_versions():
        sp = f"{HISTORY_DIR}/{v}/current_params.json"
        if os.path.exists(sp):
            d = json.load(open(sp, encoding="utf-8"))
            out.append({"version": v, "mass_g": d.get("total_mass_g"), "note": d.get("note"), "time": d.get("updated_at")})
    return out

def restore_cad_version(version: str = "prev") -> dict:
    vs = _get_versions()
    if not vs:
        return {"error": "لا توجد نسخ محفوظة في ذاكرة الزمن بعد."}
    if version == "prev":
        target = vs[-2] if len(vs) >= 2 else vs[0]
    elif version in vs:
        target = version
    else:
        return {"error": f"النسخة {version} غير موجودة. المتاح: {vs}"}

    vdir = f"{HISTORY_DIR}/{target}"
    for fn in os.listdir(vdir):
        shutil.copy2(f"{vdir}/{fn}", f"{ASM_DIR}/{fn}")
    st = json.load(open(STATE_FILE, encoding="utf-8"))
    st["version"] = target
    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    generate_2d_blueprint(st)
    print(f"⏪ [ذاكرة الزمن]: تم الاسترجاع إلى {target} بنجاح!")
    return st

def generate_2d_blueprint(state: dict, out_path: str = f"{ASM_DIR}/blueprint_2d.png"):
    p = state["params"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), facecolor="#041022")
    for ax in axes:
        ax.set_facecolor("#061830")
        ax.tick_params(colors="#66d9ff", labelsize=8)
        for sp in ax.spines.values():
            sp.set_color("#00aaff")
        ax.grid(True, color="#0a2d52", linestyle="--", linewidth=0.6)

    # 1) Front View (X-Z)
    ax = axes[0]
    ax.add_patch(patches.Rectangle((0, 0), p["base_l"], p["base_t"], lw=1.5, ec="#00f0ff", fc="#003a5c"))
    ax.add_patch(patches.Rectangle((0, p["base_t"]), p["wall_t"], p["wall_h"], lw=1.5, ec="#00f0ff", fc="#004e7c"))
    tri = [[p["wall_t"], p["base_t"]], [p["wall_t"] + p["gusset_len"], p["base_t"]], [p["wall_t"], p["base_t"] + p["gusset_len"]]]
    ax.add_patch(patches.Polygon(tri, closed=True, lw=1.5, ec="#00ffaa", fc="#004d40"))
    com = state["center_of_mass_mm"]
    ax.plot(com[0], com[2], "ro", markersize=8, label=f"CoM ({com[0]}, {com[2]})")
    ax.set_xlim(-10, p["base_l"] + 15); ax.set_ylim(-8, p["base_t"] + p["wall_h"] + 12)
    ax.set_title(f"FRONT VIEW (Base {p['base_l']}x{p['base_t']}mm | Wall {p['wall_t']}mm)", color="#00f0ff", fontsize=10)
    ax.legend(facecolor="#041022", labelcolor="#ffd700", fontsize=8)

    # 2) Top View (X-Y)
    ax = axes[1]
    ax.add_patch(patches.Rectangle((0, 0), p["base_l"], p["base_w"], lw=1.5, ec="#00f0ff", fc="#003a5c"))
    ax.add_patch(patches.Rectangle((0, 0), p["wall_t"], p["base_w"], lw=1.5, ec="#00ffaa", fc="#005580"))
    for hx, hy in [(15, 12), (15, p["base_w"]-12), (p["base_l"]-15, 12), (p["base_l"]-15, p["base_w"]-12)]:
        ax.add_patch(patches.Circle((hx, hy), 2.3, lw=1.2, ec="#ffd700", fc="#041022"))
    ax.set_xlim(-10, p["base_l"] + 12); ax.set_ylim(-10, p["base_w"] + 12)
    ax.set_title(f"TOP VIEW (Width {p['base_w']}mm | 4x M4 Holes)", color="#00f0ff", fontsize=10)

    # 3) BOM & Engineering Summary
    ax = axes[2]
    ax.axis("off")
    lines = [
        "J.A.S.P.E.R. // 2D BLUEPRINT & BOM",
        "-" * 38,
        f"Total Mass   : {state['total_mass_g']} g",
        f"CoM (X,Y,Z)  : {state['center_of_mass_mm']} mm",
        f"Max Stress   : {state['stress_mpa']} MPa",
        f"Safety Factor: {state['safety_factor']}x",
        "-" * 38,
        "BILL OF MATERIALS (STL Ready):",
    ]
    for pt in state["parts"]:
        lines.append(f"* {pt['id']:13s} | {pt['mass_g']:6.1f}g | {pt['material']}")
    ax.text(0.03, 0.95, "\n".join(lines), va="top", ha="left", color="#00ffaa", family="monospace", fontsize=8.5)

    fig.tight_layout()
    fig.savefig(out_path, dpi=140, facecolor="#041022")
    plt.close(fig)
    return out_path
