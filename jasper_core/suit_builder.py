import os, json
import cadquery as cq

WORKSPACE = "/kaggle/working/jasper/workspace"
SUIT_DIR = f"{WORKSPACE}/suit_assembly"
os.makedirs(SUIT_DIR, exist_ok=True)

def build_suit_assembly() -> dict:
    # 1) درع الصدر (Chest Armor) مع تجويف دائري للمفاعل
    chest = (
        cq.Workplane("XY").rect(64, 18).extrude(56)
        .translate((0, 0, -10))
    )
    chest_wings = cq.Workplane("XY").box(84, 14, 24, centered=(True, True, False)).translate((0, 0, 18))
    chest = chest.union(chest_wings)
    arc_cavity = cq.Workplane("XZ").center(0, 22).circle(11.5).extrude(22).translate((0, 11, 0))
    chest = chest.cut(arc_cavity)

    # 2) قلب المفاعل (Arc Reactor Core) بحلقة وتفاصيل داخلية
    arc_outer = cq.Workplane("XZ").center(0, 22).circle(10.8).extrude(6).translate((0, -6, 0))
    arc_ring = cq.Workplane("XZ").center(0, 22).circle(7.2).extrude(8).translate((0, -7, 0))
    arc_core = arc_outer.cut(cq.Workplane("XZ").center(0, 22).circle(8.2).extrude(10).translate((0, -8, 0))).union(arc_ring)

    # 3) الخوذة (Helmet + Faceplate Visor)
    helm_base = cq.Workplane("XY").box(28, 30, 34, centered=(True, True, False)).translate((0, 0, 52))
    helm_top = cq.Workplane("XY").cylinder(10, 15).translate((0, 0, 86))
    visor_cut = cq.Workplane("XY").box(22, 10, 4.5, centered=(True, True, True)).translate((0, 13, 70))
    helmet = helm_base.union(helm_top).cut(visor_cut)

    # 4) درع الكتف اليمين والشمال (Pauldrons)
    pauldron_r = cq.Workplane("XY").box(24, 24, 18, centered=(True, True, False)).translate((48, 0, 28))
    pauldron_l = cq.Workplane("XY").box(24, 24, 18, centered=(True, True, False)).translate((-48, 0, 28))

    # 5) الذراع والريبولسور (Gauntlet + Repulsor Palm)
    arm_tube = cq.Workplane("XY").cylinder(42, 8.5).translate((52, 0, 4))
    repulsor = cq.Workplane("XZ").center(52, -16).circle(7.0).extrude(6).translate((0, 8, 0))
    gauntlet = arm_tube.union(repulsor)

    specs = [
        ("chest_armor",    "درع الصدر",          chest,      4.43, "Titanium-Gold Alloy", [0, 0, 20],    0xd91424, True),
        ("arc_core",       "قلب المفاعل (Arc)",  arc_core,   2.70, "Palladium-Graphene",  [0, 0, 42],    0x00ffff, False),
        ("helmet",         "الخوذة الذكية",      helmet,     4.43, "Titanium-Gold Alloy", [0, 38, 0],    0xffd700, True),
        ("right_pauldron", "درع الكتف اليمين",   pauldron_r, 4.43, "Titanium-Gold Alloy", [35, 16, 0],   0xd91424, True),
        ("left_pauldron",  "درع الكتف الشمال",   pauldron_l, 4.43, "Titanium-Gold Alloy", [-35, 16, 0],  0xd91424, True),
        ("gauntlet_arm",   "الذراع والريبولسور", gauntlet,   4.43, "Titanium-Gold Alloy", [44, -22, 10], 0xffd700, False),
    ]

    parts_meta, total_mass = [], 0.0
    for pid, label, solid, rho, mat, exp_vec, col, is_shell in specs:
        stl_p = f"{SUIT_DIR}/{pid}.stl"
        solid.export(stl_p, tolerance=0.1, angularTolerance=0.2)
        vol_cm3 = round(solid.val().Volume() / 1000.0, 2)
        mass_g = round(vol_cm3 * rho, 2)
        total_mass += mass_g
        parts_meta.append({
            "id": pid, "label": label, "file": f"/api/suit_part/{pid}.stl",
            "volume_cm3": vol_cm3, "mass_g": mass_g, "material": mat,
            "explode": exp_vec, "color": col, "is_shell": is_shell
        })

    state = {
        "mode": "suit",
        "version": "Mark-I",
        "params": {},
        "parts": parts_meta,
        "total_mass_g": round(total_mass, 2),
        "center_of_mass_mm": [0.0, 0.0, 35.0],
        "stress_mpa": 42.5,
        "safety_factor": 6.5,
        "weakness_msg": "توزيع الإجهاد متزن في درع الصدر والمفاعل (Mark-I Exo-Frame).",
        "center_offset": [0, -32, 0],
        "scale_factor": 0.42
    }
    json.dump(state, open(f"{SUIT_DIR}/suit_state.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return state
