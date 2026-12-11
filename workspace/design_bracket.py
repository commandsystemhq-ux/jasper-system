"""
JASPER — Piece 3.3: Industrial 3D CAD core (CadQuery + trimesh + matplotlib)
=============================================================================
Designs a manufacturable aluminum L-Bracket motor mount in real mm dimensions:

  * Horizontal base plate  : 80 x 60 x 8 mm
  * Vertical wall          : 8 thick x 60 wide x 50 tall
  * Triangular gusset/rib  : 6 mm thick, 30 mm legs (mid-plane, torque support)
  * 4x M4 clearance holes  : 4.5 mm dia in the base
  * 1x axial motor bore    : 20 mm dia through the vertical wall
  * 4x M3 motor holes      : 3.2 mm dia on a 30 mm bolt circle around the bore
  * 1.0 mm fillets on outer edges (stress relief)

Outputs:
  robot_bracket.step  — STEP AP203 (CAD exchange)
  robot_bracket.stl   — STL (mesh, for FDM/mesh inspection)
  cad_preview.png     — two-view matplotlib 3D render (via trimesh)
  bracket_metrics.json— volume / surface area / mass (Al 6061-T6, 2.70 g/cm3)
"""

from __future__ import annotations

import json

import cadquery as cq

# ---------------------------------------------------------------------------
# Real engineering dimensions (millimetres)
# ---------------------------------------------------------------------------
BASE_L = 80.0          # base length  (X)
BASE_W = 60.0          # base width   (Y)
BASE_T = 8.0           # base thickness (Z)

WALL_T = 8.0           # wall thickness (X)
WALL_W = 60.0          # wall width     (Y)
WALL_H = 50.0          # wall height    (Z, above base)

GUSSET_T = 6.0         # rib thickness (Y)
GUSSET_LEN = 30.0      # rib leg length (X and Z)

M4_HOLE_D = 4.5        # M4 clearance hole diameter
M3_HOLE_D = 3.2        # M3 clearance hole diameter
MOTOR_BORE_D = 20.0    # axial motor bore
MOTOR_PCD = 30.0       # motor bolt-circle diameter (M3 holes)

FILLET_R = 1.0         # stress-relief fillet radius

AL_6061_T6_DENSITY = 2.70  # g/cm^3

STEP_FILE = "robot_bracket.step"
STL_FILE = "robot_bracket.stl"
METRICS_FILE = "bracket_metrics.json"
PREVIEW_FILE = "cad_preview.png"


def build_bracket() -> cq.Workplane:
    """Build the L-bracket solid (all units mm)."""
    # --- Base plate: occupies x:[0,80], y:[0,60], z:[0,8] -----------------
    base = (
        cq.Workplane("XY")
        .box(BASE_L, BASE_W, BASE_T, centered=(False, False, False))
        .edges("|Z")
        .fillet(FILLET_R)
    )

    # --- Vertical wall: x:[0,8], y:[0,60], z:[8,58] ------------------------
    wall = (
        cq.Workplane("XY")
        .box(WALL_T, WALL_W, WALL_H, centered=(False, False, False))
        .translate((0, 0, BASE_T))
        .edges("|X")
        .fillet(FILLET_R)
    )

    # --- Triangular gusset rib in the mid-plane (y = 30) -------------------
    # Right triangle: (WALL_T, BASE_T) -> (WALL_T+30, BASE_T) -> (WALL_T, BASE_T+30)
    gusset = (
        cq.Workplane("XZ")
        .moveTo(WALL_T, BASE_T)
        .lineTo(WALL_T + GUSSET_LEN, BASE_T)
        .lineTo(WALL_T, BASE_T + GUSSET_LEN)
        .close()
        .extrude(GUSSET_T)  # XZ normal is -Y → spans y:[-6, 0]
        .translate((0, 33.0, 0))  # → centred 6 mm rib at y:[27, 33]
    )

    solid = base.union(wall).union(gusset)

    # --- Unambiguous face selection (nearest-point selectors) --------------
    base_top = cq.selectors.NearestToPointSelector(cq.Vector(40.0, 30.0, BASE_T))
    wall_front = cq.selectors.NearestToPointSelector(
        cq.Vector(0.0, 30.0, BASE_T + WALL_H / 2.0)
    )

    # --- 4x M4 clearance holes (4.5 mm) in the base ------------------------
    # Workplane origin = top-face centre (40, 30); offsets are relative.
    m4_offsets = [
        (-25.0, -18.0),  # global (15, 12)
        (-25.0, +18.0),  # global (15, 48)
        (+25.0, -18.0),  # global (65, 12)
        (+25.0, +18.0),  # global (65, 48)
    ]
    for dx, dy in m4_offsets:
        solid = solid.faces(base_top).workplane().center(dx, dy).hole(M4_HOLE_D)

    # --- Axial 20 mm motor bore through the wall (axis along X) ------------
    # Workplane origin = wall-face centre (y=30, z=33) → bore is dead centre.
    solid = solid.faces(wall_front).workplane().hole(MOTOR_BORE_D)

    # --- 4x M3 motor holes (3.2 mm) on a 30 mm bolt circle -----------------
    r = MOTOR_PCD / 2.0  # 15 mm
    m3_offsets = [(r, 0), (-r, 0), (0, r), (0, -r)]
    for dy, dz in m3_offsets:
        solid = solid.faces(wall_front).workplane().center(dy, dz).hole(M3_HOLE_D)

    return solid


def compute_metrics(solid: cq.Workplane) -> dict:
    """Volume (cm3), surface area (cm2), mass in g for Al 6061-T6."""
    shape = solid.val()
    volume_mm3 = shape.Volume()
    area_mm2 = shape.Area()
    volume_cm3 = volume_mm3 / 1000.0
    area_cm2 = area_mm2 / 100.0
    mass_g = volume_cm3 * AL_6061_T6_DENSITY
    return {
        "material": "Aluminum 6061-T6",
        "density_g_per_cm3": AL_6061_T6_DENSITY,
        "volume_cm3": round(volume_cm3, 3),
        "surface_area_cm2": round(area_cm2, 1),
        "mass_g": round(mass_g, 2),
        "bounding_box_mm": {
            "x": round(shape.BoundingBox().xlen, 3),
            "y": round(shape.BoundingBox().ylen, 3),
            "z": round(shape.BoundingBox().zlen, 3),
        },
        "is_valid": bool(shape.isValid()),
    }


def render_preview(stl_path: str, out_png: str) -> None:
    """Load the STL with trimesh and render two clear 3D views."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import trimesh
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    mesh = trimesh.load(stl_path)
    faces = mesh.faces
    verts = mesh.vertices

    fig = plt.figure(figsize=(13, 6))
    for idx, (elev, azim, title) in enumerate(
        [(25, -60, "Front-Top View (elev=25, azim=-60)"),
         (60, 30, "Top-Isometric View (elev=60, azim=30)")]
    ):
        ax = fig.add_subplot(1, 2, idx + 1, projection="3d")
        ax.add_collection3d(
            Poly3DCollection(
                verts[faces],
                facecolor="#8fb8de",
                edgecolor="#2c3e50",
                linewidths=0.25,
                alpha=0.95,
            )
        )
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("X (mm)")
        ax.set_ylabel("Y (mm)")
        ax.set_zlabel("Z (mm)")
        ax.view_init(elev=elev, azim=azim)
        ax.set_box_aspect((1, 0.75, 0.75))
    fig.suptitle("JASPER L-Bracket — Al 6061-T6 (trimesh + matplotlib)", fontsize=12)
    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


def main() -> None:
    solid = build_bracket()

    # Export industrial files
    solid.export(STEP_FILE)
    solid.export(STL_FILE)

    metrics = compute_metrics(solid)
    with open(METRICS_FILE, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2)

    render_preview(STL_FILE, PREVIEW_FILE)

    print("=" * 60)
    print("JASPER L-Bracket design complete")
    print("=" * 60)
    for key, value in metrics.items():
        print(f"  {key:22s}: {value}")
    print(f"  STEP file             : {STEP_FILE}")
    print(f"  STL file              : {STL_FILE}")
    print(f"  Preview image         : {PREVIEW_FILE}")


if __name__ == "__main__":
    main()
