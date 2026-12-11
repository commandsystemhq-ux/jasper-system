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

All holes are cut with ABSOLUTE-coordinate cylinders (``.cut()``) so their
positions are unambiguous and independent of fragile face-selector heuristics.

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

AL_6061_T6_DENSITY = 2.70  # g/cm^3

# --- Absolute hole positions (mm) ------------------------------------------
# Wall centre-line (the bore + M3 circle are centred here).
WALL_CY = 30.0                       # wall centre Y
WALL_CZ = BASE_T + WALL_H / 2.0      # wall centre Z = 33.0

# 4x M4 clearance holes in the base (axis Z), symmetric about the base centre.
M4_POSITIONS = [
    (15.0, 12.0),
    (15.0, 48.0),
    (65.0, 12.0),
    (65.0, 48.0),
]

# 4x M3 motor holes on a 30 mm bolt circle around the bore (axis X).
_M3_R = MOTOR_PCD / 2.0
M3_POSITIONS = [
    (WALL_CY + _M3_R, WALL_CZ),
    (WALL_CY - _M3_R, WALL_CZ),
    (WALL_CY, WALL_CZ + _M3_R),
    (WALL_CY, WALL_CZ - _M3_R),
]

STEP_FILE = "robot_bracket.step"
STL_FILE = "robot_bracket.stl"
METRICS_FILE = "bracket_metrics.json"
PREVIEW_FILE = "cad_preview.png"


# ---------------------------------------------------------------------------
# Absolute-coordinate cylinder primitives (robust hole cutting)
# ---------------------------------------------------------------------------
def _cyl_z(x: float, y: float, radius: float, z0: float, z1: float) -> cq.Workplane:
    """Solid cylinder along +Z centred at (x, y), spanning z:[z0, z1]."""
    return (
        cq.Workplane("XY")
        .center(x, y)
        .circle(radius)
        .extrude(z1 - z0)
        .translate((0.0, 0.0, z0))
    )


def _cyl_x(y: float, z: float, radius: float, x0: float, x1: float) -> cq.Workplane:
    """Solid cylinder along +X centred at (y, z), spanning x:[x0, x1]."""
    return (
        cq.Workplane("YZ")
        .center(y, z)
        .circle(radius)
        .extrude(x1 - x0)
        .translate((x0, 0.0, 0.0))
    )


def build_bracket() -> cq.Workplane:
    """Build the L-bracket solid (all units mm).

    Strategy: build the three positive solids (base, wall, gusset), union them,
    then cut every hole with an absolute-coordinate cylinder. This avoids the
    fragile ``faces(selector).workplane().center(...).hole(...)`` path and
    guarantees each hole lands exactly where the coordinates say.
    """
    # --- Base plate: x:[0,80], y:[0,60], z:[0,8] ---------------------------
    base = (
        cq.Workplane("XY")
        .box(BASE_L, BASE_W, BASE_T, centered=(False, False, False))
    )

    # --- Vertical wall: x:[0,8], y:[0,60], z:[8,58] ------------------------
    wall = (
        cq.Workplane("XY")
        .box(WALL_T, WALL_W, WALL_H, centered=(False, False, False))
        .translate((0.0, 0.0, BASE_T))
    )

    # --- Triangular gusset rib in the mid-plane (centred at y = 30) --------
    # Right triangle in the XZ plane filling the wall/base corner:
    #   (WALL_T, BASE_T) -> (WALL_T+30, BASE_T) -> (WALL_T, BASE_T+30)
    gusset = (
        cq.Workplane("XZ")
        .moveTo(WALL_T, BASE_T)
        .lineTo(WALL_T + GUSSET_LEN, BASE_T)
        .lineTo(WALL_T, BASE_T + GUSSET_LEN)
        .close()
        .extrude(GUSSET_T)  # XZ normal is -Y, so extrudes to y:[-6, 0]
        .translate((0.0, 30.0 + GUSSET_T / 2.0, 0.0))  # -> y:[27, 33]
    )

    solid = base.union(wall).union(gusset)

    # --- 4x M4 clearance holes (4.5 mm) in the base (axis Z) ---------------
    for hx, hy in M4_POSITIONS:
        solid = solid.cut(_cyl_z(hx, hy, M4_HOLE_D / 2.0, -1.0, BASE_T + 1.0))

    # --- Axial 20 mm motor bore through the wall (axis X) ------------------
    solid = solid.cut(_cyl_x(WALL_CY, WALL_CZ, MOTOR_BORE_D / 2.0, -1.0, WALL_T + 1.0))

    # --- 4x M3 motor holes (3.2 mm) on the 30 mm bolt circle (axis X) ------
    for hy, hz in M3_POSITIONS:
        solid = solid.cut(_cyl_x(hy, hz, M3_HOLE_D / 2.0, -1.0, WALL_T + 1.0))

    return solid


def count_cylindrical_faces(solid: cq.Workplane) -> int:
    """Number of cylindrical faces == number of drilled hole walls."""
    return sum(1 for f in solid.val().Faces() if f.geomType() == "CYLINDER")


def compute_metrics(solid: cq.Workplane) -> dict:
    """Volume (cm3), surface area (cm2), mass in g for Al 6061-T6."""
    shape = solid.val()
    volume_mm3 = shape.Volume()
    area_mm2 = shape.Area()
    volume_cm3 = volume_mm3 / 1000.0
    area_cm2 = area_mm2 / 100.0
    mass_g = volume_cm3 * AL_6061_T6_DENSITY
    bb = shape.BoundingBox()
    return {
        "material": "Aluminum 6061-T6",
        "density_g_per_cm3": AL_6061_T6_DENSITY,
        "volume_cm3": round(volume_cm3, 3),
        "surface_area_cm2": round(area_cm2, 1),
        "mass_g": round(mass_g, 2),
        "hole_count": count_cylindrical_faces(solid),
        "bounding_box_mm": {
            "x": round(bb.xlen, 3),
            "y": round(bb.ylen, 3),
            "z": round(bb.zlen, 3),
        },
        "is_valid": bool(shape.isValid()),
    }


def render_preview(stl_path: str, out_png: str) -> None:
    """Load the STL with trimesh and render three clear shaded 3D views.

    View 1 (top-down)   : shows the 4x M4 base holes on the top face.
    View 2 (front-on)   : shows the 20 mm bore + 4x M3 holes on the wall face.
    View 3 (isometric)  : shows the gusset rib + overall L-shape.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import trimesh
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    mesh = trimesh.load(stl_path)
    tris = mesh.vertices[mesh.faces]

    # Compute per-face shading based on normals for a clean solid look
    face_normals = mesh.face_normals
    # Light direction (from upper-right-front)
    light_dir = np.array([0.5, -0.5, 0.7])
    light_dir /= np.linalg.norm(light_dir)
    brightness = np.abs(face_normals @ light_dir).reshape(-1, 1)
    # Map to a blue-grey palette
    base_color = np.array([0.62, 0.78, 0.91])  # light steel blue
    dark_color = np.array([0.25, 0.35, 0.50])  # dark steel blue
    face_colors = dark_color + brightness * (base_color - dark_color)
    face_colors = np.clip(face_colors, 0, 1)

    views = [
        (85, -45, "Top view — 4× M4 base holes"),
        (5, 180, "Front view — 20 mm bore + 4× M3"),
        (30, -60, "Isometric — gusset rib + L-shape"),
    ]
    fig = plt.figure(figsize=(18, 6))
    for idx, (elev, azim, title) in enumerate(views):
        ax = fig.add_subplot(1, 3, idx + 1, projection="3d")
        ax.add_collection3d(
            Poly3DCollection(
                tris,
                facecolors=face_colors,
                edgecolor="none",
                linewidths=0,
                alpha=1.0,
            )
        )
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_xlabel("X (mm)", fontsize=9)
        ax.set_ylabel("Y (mm)", fontsize=9)
        ax.set_zlabel("Z (mm)", fontsize=9)
        ax.view_init(elev=elev, azim=azim)
        ax.set_box_aspect((1, 0.75, 0.75))
        ax.tick_params(labelsize=8)
    fig.suptitle(
        "JASPER L-Bracket — Al 6061-T6 (CadQuery → STL → trimesh)",
        fontsize=14,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_png, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    solid = build_bracket()

    # Export industrial files (fine tessellation for clean circles)
    solid.export(STEP_FILE)
    solid.export(STL_FILE, tolerance=0.05, angularTolerance=0.1)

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
