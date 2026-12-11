"""tesla_optimizer.py — L-Bracket multi-material optimizer (CadQuery).

Builds 60 L-Bracket designs (15 dimension variants × 4 materials),
computes real mass from CadQuery volume, bending stress under 60 N·m,
safety factor, filters SF < 2.0, ranks by score, exports best as STEP/STL,
and plots a Pareto scatter.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ─── Constants ───────────────────────────────────────────────────────────────
LENGTH = 80.0  # mm
WIDTH = 60.0  # mm
HEIGHT = 50.0  # mm
MOMENT_NMM = 60_000.0  # 60 N·m in N·mm
MIN_SF = 2.0
N_HOLES = 9
HOLE_D = 5.0  # mm

# ─── Materials ───────────────────────────────────────────────────────────────
MATERIALS = [
    {"name": "Aluminum 6061-T6", "density_g_cm3": 2.70, "yield_MPa": 276.0, "cost_rel": 1.0},
    {"name": "Titanium Ti-6Al-4V", "density_g_cm3": 4.43, "yield_MPa": 880.0, "cost_rel": 6.0},
    {"name": "Magnesium AZ31B", "density_g_cm3": 1.77, "yield_MPa": 200.0, "cost_rel": 2.2},
    {"name": "Carbon-Fiber PEEK", "density_g_cm3": 1.60, "yield_MPa": 210.0, "cost_rel": 4.5},
]

# ─── 15 dimension variants (base_t, wall_t, gusset_len, gusset_t) ───────────
DIM_VARIANTS = [
    (4.0, 4.0, 15.0, 4.0),
    (4.0, 4.0, 20.0, 5.0),
    (4.0, 5.0, 15.0, 4.0),
    (4.0, 5.0, 20.0, 5.0),
    (5.0, 4.0, 15.0, 4.0),
    (5.0, 4.0, 20.0, 5.0),
    (5.0, 5.0, 15.0, 4.0),
    (5.0, 5.0, 20.0, 5.0),
    (5.0, 6.0, 20.0, 5.0),
    (6.0, 4.0, 15.0, 5.0),
    (6.0, 5.0, 15.0, 5.0),
    (6.0, 5.0, 20.0, 5.0),
    (6.0, 6.0, 20.0, 6.0),
    (7.0, 5.0, 20.0, 5.0),
    (8.0, 6.0, 25.0, 6.0),
]


@dataclass
class DesignResult:
    idx: int
    material: str
    base_t: float
    wall_t: float
    gusset_len: float
    gusset_t: float
    volume_mm3: float
    mass_g: float
    section_modulus_mm3: float
    stress_MPa: float
    safety_factor: float
    score: float
    passed: bool


def build_bracket_v2(base_t: float, wall_t: float, gusset_len: float, gusset_t: float) -> cq.Workplane:
    """Build an L-Bracket with base plate, vertical wall, corner gusset, and 9 holes.

    Dimensions:
      - Base plate: LENGTH × WIDTH × base_t
      - Wall: LENGTH × HEIGHT × wall_t (vertical, at one end of base)
      - Gusset: triangular rib in the corner connecting base and wall
      - 9 holes: 3×3 grid on base plate (4 on wall)
    """
    # Base plate
    base = (
        cq.Workplane("XY")
        .box(LENGTH, WIDTH, base_t, centered=(True, True, False))
    )

    # Vertical wall at x = -LENGTH/2 side
    wall = (
        cq.Workplane("XY")
        .box(wall_t, WIDTH, HEIGHT, centered=(False, True, False))
        .translate((0, 0, base_t))
    )

    # Corner gusset (triangular rib in XZ plane, centered on Y)
    gusset = (
        cq.Workplane("XZ")
        .moveTo(0, 0)
        .lineTo(gusset_len, 0)
        .lineTo(0, gusset_len)
        .close()
        .extrude(gusset_t)
        .translate((0, WIDTH / 2 + gusset_t / 2, base_t))
    )

    # Combine
    bracket = base.union(wall).union(gusset)

    # 9 holes: 3×3 grid on base plate (through base_t)
    hole_spacing_x = LENGTH / 4.0
    hole_spacing_y = WIDTH / 4.0
    for i in range(3):
        for j in range(3):
            hx = -LENGTH / 2 + hole_spacing_x * (i + 1)
            hy = -WIDTH / 2 + hole_spacing_y * (j + 1)
            bracket = bracket.faces(">Z").workplane().pushPoints([(hx, hy)]).hole(HOLE_D)

    # 4 holes on wall (2×2 grid)
    wall_hole_spacing = HEIGHT / 3.0
    for i in range(2):
        for j in range(2):
            wz = base_t + wall_hole_spacing * (i + 1)
            wy = -WIDTH / 2 + (WIDTH / 3.0) * (j + 1)
            bracket = bracket.faces("<X").workplane().pushPoints([(wy, wz)]).hole(HOLE_D)

    return bracket


def compute_section_modulus(base_t: float, wall_t: float, gusset_len: float, gusset_t: float) -> float:
    """Estimate section modulus (mm³) for bending about the base-wall joint.

    Simplified: treat the wall as a rectangular beam of width=WIDTH, thickness=wall_t,
    height=HEIGHT, plus gusset contribution.
    I = (WIDTH * wall_t^3 * HEIGHT + gusset_contribution) / 12
    S = I / c  where c = HEIGHT/2
    """
    # Wall as cantilever beam (bending about horizontal axis)
    I_wall = WIDTH * wall_t**3 * HEIGHT / 12.0
    # Gusset adds stiffness (approximate as triangular area moment)
    I_gusset = gusset_t * gusset_len**3 / 36.0  # triangle about base
    I_total = I_wall + I_gusset
    c = HEIGHT / 2.0
    S = I_total / c
    return S


def score_design(mass_g: float, sf: float, cost_rel: float) -> float:
    """Score = SF / (mass_g * cost_rel). Higher is better."""
    if mass_g <= 0:
        return 0.0
    return sf / (mass_g * cost_rel)


def run_optimization() -> list[DesignResult]:
    """Run all 60 designs and return results."""
    results: list[DesignResult] = []
    idx = 0
    for mat in MATERIALS:
        for (bt, wt, gl, gt) in DIM_VARIANTS:
            # Build and get volume
            bracket = build_bracket_v2(bt, wt, gl, gt)
            volume_mm3 = bracket.val().Volume()  # mm³

            # Mass in grams (density in g/cm³ = g/mm³ * 1000 → g/cm³ / 1000 = g/mm³)
            density_g_mm3 = mat["density_g_cm3"] / 1000.0
            mass_g = volume_mm3 * density_g_mm3

            # Section modulus and stress
            S = compute_section_modulus(bt, wt, gl, gt)
            stress_MPa = MOMENT_NMM / S  # N·mm / mm³ = N/mm² = MPa

            # Safety factor
            sf = mat["yield_MPa"] / stress_MPa if stress_MPa > 0 else float("inf")

            # Score
            sc = score_design(mass_g, sf, mat["cost_rel"])

            passed = sf >= MIN_SF
            results.append(
                DesignResult(
                    idx=idx,
                    material=mat["name"],
                    base_t=bt,
                    wall_t=wt,
                    gusset_len=gl,
                    gusset_t=gt,
                    volume_mm3=round(volume_mm3, 2),
                    mass_g=round(mass_g, 3),
                    section_modulus_mm3=round(S, 2),
                    stress_MPa=round(stress_MPa, 3),
                    safety_factor=round(sf, 3),
                    score=round(sc, 6),
                    passed=passed,
                )
            )
            idx += 1
    return results


def export_best(bracket: cq.Workplane, step_path: str, stl_path: str) -> None:
    """Export the best bracket as STEP and STL."""
    cq.exporters.export(bracket, step_path, exportType="STEP")
    cq.exporters.export(bracket, stl_path, exportType="STL")


def plot_pareto(results: list[DesignResult], png_path: str) -> None:
    """Plot mass vs safety factor, highlight top 3."""
    _fig, ax = plt.subplots(figsize=(10, 7))

    colors = {
        "Aluminum 6061-T6": "#4A90D9",
        "Titanium Ti-6Al-4V": "#E74C3C",
        "Magnesium AZ31B": "#2ECC71",
        "Carbon-Fiber PEEK": "#F39C12",
    }

    for r in results:
        c = colors.get(r.material, "#999")
        marker = "o" if r.passed else "x"
        ax.scatter(r.mass_g, r.safety_factor, c=c, marker=marker, s=50, alpha=0.7, edgecolors="k", linewidths=0.5)

    # Top 3 by score (among passed)
    passed = [r for r in results if r.passed]
    passed.sort(key=lambda r: r.score, reverse=True)
    top3 = passed[:3]
    for i, r in enumerate(top3):
        ax.scatter(r.mass_g, r.safety_factor, marker="*", s=400, c="gold", edgecolors="black", linewidths=1.5, zorder=5)
        ax.annotate(f"#{i+1} {r.material[:12]}\n{r.mass_g:.1f}g SF={r.safety_factor:.1f}",
                    (r.mass_g, r.safety_factor), textcoords="offset points", xytext=(10, 10),
                    fontsize=8, fontweight="bold")

    ax.axhline(y=MIN_SF, color="red", linestyle="--", alpha=0.5, label=f"Min SF = {MIN_SF}")
    ax.set_xlabel("Mass (g)")
    ax.set_ylabel("Safety Factor")
    ax.set_title("L-Bracket Pareto: Mass vs Safety Factor (60 designs)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(png_path, dpi=150)
    plt.close()


def main() -> None:
    print("=" * 70)
    print("JASPER L-Bracket Optimizer — 60 designs (15 dims × 4 materials)")
    print("=" * 70)

    results = run_optimization()

    # Save all results
    out_json = "tesla_results.json"
    with open(out_json, "w") as f:
        json.dump([asdict(r) for r in results], f, indent=2)
    print(f"\n✅ Saved {len(results)} results → {out_json}")

    # Filter and rank
    passed = [r for r in results if r.passed]
    passed.sort(key=lambda r: r.score, reverse=True)
    print(f"✅ Passed (SF ≥ {MIN_SF}): {len(passed)}/{len(results)}")

    if not passed:
        print("⚠️  No designs passed! Lowering threshold check...")
        return

    # Export best
    best = passed[0]
    print(f"\n🏆 BEST: {best.material} | base_t={best.base_t} wall_t={best.wall_t} "
          f"gusset={best.gusset_len}×{best.gusset_t} | mass={best.mass_g}g "
          f"SF={best.safety_factor} score={best.score}")

    bracket = build_bracket_v2(best.base_t, best.wall_t, best.gusset_len, best.gusset_t)
    export_best(bracket, "best_bracket.step", "best_bracket.stl")
    print("✅ Exported → best_bracket.step, best_bracket.stl")

    # Plot
    plot_pareto(results, "tesla_pareto.png")
    print("✅ Plotted → tesla_pareto.png")

    # Top 3 table
    print("\n" + "─" * 70)
    print(f"{'#':<3} {'Material':<22} {'base_t':<7} {'wall_t':<7} {'gusset':<12} {'Mass(g)':<9} {'SF':<7} {'Score':<10}")
    print("─" * 70)
    for i, r in enumerate(passed[:3], 1):
        print(f"{i:<3} {r.material:<22} {r.base_t:<7.1f} {r.wall_t:<7.1f} "
              f"{r.gusset_len:.0f}×{r.gusset_t:.0f}   {r.mass_g:<9.2f} {r.safety_factor:<7.2f} {r.score:<10.6f}")
    print("─" * 70)


if __name__ == "__main__":
    main()
