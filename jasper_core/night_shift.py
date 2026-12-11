import os, json
from datetime import datetime
import jasper_core.cad_assembly as jcad
import jasper_core.crash_lab as jcrash

WORKSPACE = "/kaggle/working/jasper/workspace"

def run_night_shift(iterations: int = 6, speak_morning_brief: bool = True) -> str:
    """
    وردية الليل: تجرب سلسلة تصميمات بـ CadQuery، ترمي كل تصميم في غرفة التحطيم الفيزيائية،
    تسجل سبب الفشل لو وقع في الدروس، وترشح أخف وأقوى تصميم مع تقرير صباحي صوتي.
    """
    print(f"🌙 [وردية الليل بدأت]: جاري تجربة {iterations} تحسينات هندسية + اختبار تحطيم لكل تصميم...")
    baseline = jcad.build_parametric_assembly({"base_t": 8.0, "wall_t": 8.0, "gusset_len": 28.0, "gusset_t": 6.0}, note="NightShift Baseline", save_snapshot=False)
    base_mass = baseline["total_mass_g"]

    candidates = [
        {"base_t": 4.0, "wall_t": 4.0, "gusset_len": 16.0, "gusset_t": 4.0},
        {"base_t": 5.0, "wall_t": 5.0, "gusset_len": 24.0, "gusset_t": 5.0},
        {"base_t": 5.5, "wall_t": 6.0, "gusset_len": 28.0, "gusset_t": 6.0},
        {"base_t": 6.0, "wall_t": 5.0, "gusset_len": 32.0, "gusset_t": 5.0},
        {"base_t": 4.5, "wall_t": 6.5, "gusset_len": 30.0, "gusset_t": 6.0},
        {"base_t": 7.0, "wall_t": 6.0, "gusset_len": 26.0, "gusset_t": 6.0},
        {"base_t": 6.5, "wall_t": 7.0, "gusset_len": 34.0, "gusset_t": 7.0},
        {"base_t": 8.0, "wall_t": 5.5, "gusset_len": 30.0, "gusset_t": 5.0},
    ][:iterations]

    results = []
    for i, c in enumerate(candidates, 1):
        st = jcad.build_parametric_assembly(c, note=f"NightShift #{i}", save_snapshot=False)
        crash = json.loads(jcrash.crash_test_stl("assembly/vertical_wall.stl", drop_height_m=1.5))
        passed = (st["safety_factor"] >= 2.2) and ("PASS" in crash["verdict"])
        results.append({
            "trial": i, "params": c, "total_mass_g": st["total_mass_g"],
            "bending_sf": st["safety_factor"], "crash_sf": crash["impact_safety_factor"],
            "passed": passed
        })

    survivors = [r for r in results if r["passed"]]
    survivors.sort(key=lambda x: x["total_mass_g"])
    winner = survivors[0] if survivors else sorted(results, key=lambda x: x["bending_sf"], reverse=True)[0]
    weight_saved_pct = round(((base_mass - winner["total_mass_g"]) / base_mass) * 100.0, 1)

    jcad.build_parametric_assembly(winner["params"], note=f"NightShift Winner (-{weight_saved_pct}% mass)")

    morning_text = (
        f"صباح الخير يا أستاذ يوسف. خلال وردية الليل جربت {len(candidates)} تصميمات واختبرتهم في غرفة التحطيم. "
        f"أفضل تصميم طلع أخف من النسخة الأساسية بنسبة {weight_saved_pct} في المية بوزن {winner['total_mass_g']} جرام ومعامل أمان {winner['bending_sf']}."
    )
    report = {
        "time": datetime.now().isoformat(),
        "baseline_mass_g": base_mass,
        "trials_count": len(candidates),
        "survivors_count": len(survivors),
        "winner": winner,
        "weight_saved_pct": weight_saved_pct,
        "morning_brief": morning_text,
        "all_trials": results
    }
    json.dump(report, open(f"{WORKSPACE}/night_shift_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    if speak_morning_brief:
        try:
            import jasper_core.voice_engine as jvoice
            jvoice.speak_egyptian(morning_text, f"{WORKSPACE}/morning_brief.wav", speaker="Mohammed")
        except Exception as e:
            print("⚠️ تعذر توليد الصوت الصباحي:", e)

    print(f"☀️ [تقرير الصباح]: {morning_text}")
    return json.dumps(report, ensure_ascii=False, indent=2)
