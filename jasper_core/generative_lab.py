import os, json, random
import numpy as np
import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

WORKSPACE = "/kaggle/working/jasper/workspace"

def run_generative_design(generations: int = 20, pop_size: int = 50, torque_nm: float = 60.0) -> str:
    """
    خوارزمية جينية للتصميم التطوري (Generative Design):
    تجرب generations * pop_size شكل (افتراضياً 1000 شكل) بتفريغات هندسية ذكية وتختار أخف وأقوى تصميم،
    ثم تبنيه فعلاً في CadQuery كـ evolved_winner.step و evolved_winner.stl!
    """
    random.seed(42)
    materials = [
        ("Aluminum 6061-T6", 2.70, 276.0, 1.0),
        ("Titanium Ti-6Al-4V", 4.43, 880.0, 6.0),
        ("Magnesium AZ31B", 1.77, 200.0, 2.2),
    ]

    # الجينوم: [base_t(3..10), wall_t(3..10), gusset_len(15..38), gusset_t(3..8), cutout_ratio(0.0..0.55), mat_idx(0..2)]
    def random_gene():
        return [random.uniform(3.0, 10.0), random.uniform(3.0, 10.0), random.uniform(15.0, 38.0),
                random.uniform(3.0, 8.0), random.uniform(0.0, 0.52), random.randint(0, 2)]

    def evaluate(g):
        bt, wt, gl, gt, cut, mi = g
        mat_name, rho, yld, cost = materials[mi]
        # حجم تقريبي مع تفريغات تخفيف الوزن (Lightening pockets)
        vol_base = 80 * 60 * bt * (1.0 - 0.55 * cut)
        vol_wall = wt * 60 * 50 * (1.0 - 0.40 * cut)
        vol_gusset = 0.5 * gl * gl * gt
        mass_g = ((vol_base + vol_wall + vol_gusset) / 1000.0) * rho

        # الإجهاد عند جذر المفصل (التفريغ في المناطق قليلة الإجهاد يقلل القوة بنسبة طفيفة 12% فقط)
        eff_t = wt + gt * (gl / 50.0) * 0.65
        sec_mod = (60.0 * (eff_t ** 2)) / 6.0 * (1.0 - 0.12 * cut)
        stress = (torque_nm * 1000.0) / max(sec_mod, 1.0)
        sf = yld / max(stress, 0.1)
        if sf < 2.5:
            return -1000.0 + sf, mass_g, sf, mat_name
        fitness = (1000.0 / mass_g) + min(sf, 8.0) * 0.6 - (cost * 0.35)
        return fitness, mass_g, sf, mat_name

    pop = [random_gene() for _ in range(pop_size)]
    best_hist, avg_mass_hist = [], []
    hall_of_fame = []

    for gen in range(generations):
        scored = [(evaluate(g), g) for g in pop]
        scored.sort(key=lambda x: x[0][0], reverse=True)
        top_fit, top_mass, top_sf, top_mat = scored[0][0]
        best_hist.append(top_fit)
        valid_masses = [s[0][1] for s in scored if s[0][0] > 0]
        avg_mass_hist.append(float(np.mean(valid_masses)) if valid_masses else 200.0)
        hall_of_fame.append((scored[0][0], scored[0][1]))

        # التوريث + التزاوج + الطفرة
        elites = [s[1] for s in scored[:10]]
        next_pop = elites[:]
        while len(next_pop) < pop_size:
            p1, p2 = random.choice(scored[:20])[1], random.choice(scored[:20])[1]
            child = [p1[i] if random.random() < 0.5 else p2[i] for i in range(6)]
            if random.random() < 0.35:
                idx = random.randint(0, 5)
                if idx == 5: child[5] = random.randint(0, 2)
                else: child[idx] = max(2.8, min(38.0 if idx == 2 else (0.52 if idx == 4 else 10.0), child[idx] * random.uniform(0.85, 1.15)))
            next_pop.append(child)
        pop = next_pop

    hall_of_fame.sort(key=lambda x: x[0][0], reverse=True)
    (w_fit, _, w_sf, w_mat), w_gene = hall_of_fame[0]
    bt, wt, gl, gt, cut, mi = [round(x, 2) if i < 5 else x for i, x in enumerate(w_gene)]

    # بناء التصميم الفائز التطوري فعلياً في CadQuery مع تفريغات تخفيف الوزن (Generative Cutouts)!
    base = cq.Workplane("XY").box(80, 60, bt, centered=(False, False, False))
    wall = cq.Workplane("XY").box(wt, 60, 50, centered=(False, False, False)).translate((0, 0, bt))
    gusset = cq.Workplane("XZ").moveTo(wt, bt).lineTo(wt + gl, bt).lineTo(wt, bt + gl).close().extrude(gt).translate((0, 30 + gt / 2.0, 0))
    solid = base.union(wall).union(gusset)

    # إضافة فتحات تخفيف الوزن المثلثة/الدائرية التطورية في المناطق الآمنة
    if cut > 0.15:
        pocket_r = min(11.0, max(4.0, cut * 18.0))
        for px, py in [(48.0, 18.0), (48.0, 42.0)]:
            cyl = cq.Workplane("XY").center(px, py).circle(pocket_r).extrude(bt + 2).translate((0, 0, -1))
            solid = solid.cut(cyl)
    bore = cq.Workplane("YZ").center(30, bt + 25).circle(10.0).extrude(wt + 2).translate((-1, 0, 0))
    solid = solid.cut(bore)

    stl_out = os.path.join(WORKSPACE, "evolved_winner.stl")
    step_out = os.path.join(WORKSPACE, "evolved_winner.step")
    solid.export(stl_out, tolerance=0.08, angularTolerance=0.15)
    solid.export(step_out)
    real_vol_cm3 = solid.val().Volume() / 1000.0
    real_mass_g = round(real_vol_cm3 * materials[mi][1], 2)

    # رسم منحنى التطور
    fig, ax = plt.subplots(figsize=(9, 4), facecolor="#041022")
    ax.set_facecolor("#061830"); ax.tick_params(colors="#66d9ff")
    for sp in ax.spines.values(): sp.set_color("#00aaff")
    ax.grid(True, color="#0a2d52", linestyle="--", linewidth=0.6)
    ax.plot(range(1, generations + 1), best_hist, color="#00ffaa", marker="o", lw=2, label="Best Fitness")
    ax.set_title(f"Generative Design Evolution ({generations * pop_size} Variants Tested)", color="#00f0ff")
    ax.set_xlabel("Generation", color="#9ec5ff"); ax.set_ylabel("Fitness Score", color="#9ec5ff")
    ax.legend(facecolor="#041022", labelcolor="#fff")
    fig.tight_layout()
    fig.savefig(os.path.join(WORKSPACE, "evolution_curve.png"), dpi=130, facecolor="#041022")
    plt.close(fig)

    out = {
        "total_variants_evaluated": generations * pop_size,
        "winner_material": w_mat,
        "evolved_dimensions_mm": {"base_t": bt, "wall_t": wt, "gusset_len": gl, "gusset_t": gt, "lightening_cutout_ratio": cut},
        "cadquery_verified_mass_g": real_mass_g,
        "safety_factor": round(w_sf, 2),
        "exported_files": ["evolved_winner.stl", "evolved_winner.step", "evolution_curve.png"]
    }
    print(f"🧬 [التصميم التطوري]: اختبر {generations*pop_size} شكل -> الفائز {w_mat} بوزن حقيقي {real_mass_g}g و SF={round(w_sf,2)}x!")
    return json.dumps(out, ensure_ascii=False, indent=2)
