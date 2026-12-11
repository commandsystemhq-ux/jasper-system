"""Pytest suite for the JASPER L-Bracket CAD design (piece 3.3).

Covers:
  * BRep validity + bounding box
  * Volume / mass sanity (with holes + gusset accounted for)
  * Presence of all 9 drilled holes (4x M4 + 1 bore + 4x M3)
  * Presence of the triangular gusset rib
  * STEP + STL export, reload, watertightness, volume match
  * trimesh point-inclusion checks (holes are hollow, solid is solid)
  * metrics JSON consistency
"""

import json
import math
import os

import cadquery as cq
import trimesh

from design_bracket import (
    AL_6061_T6_DENSITY,
    BASE_L,
    BASE_T,
    BASE_W,
    M3_HOLE_D,
    M3_POSITIONS,
    M4_HOLE_D,
    M4_POSITIONS,
    METRICS_FILE,
    MOTOR_BORE_D,
    PREVIEW_FILE,
    STEP_FILE,
    STL_FILE,
    WALL_CY,
    WALL_CZ,
    WALL_H,
    WALL_T,
    build_bracket,
    count_cylindrical_faces,
)


def test_solid_is_valid():
    solid = build_bracket()
    shape = solid.val()
    assert shape.isValid(), "CadQuery solid must be a valid BRep"
    assert shape.Volume() > 0


def test_bounding_box_dimensions():
    solid = build_bracket()
    bb = solid.val().BoundingBox()
    assert math.isclose(bb.xlen, BASE_L, abs_tol=0.01)
    assert math.isclose(bb.ylen, BASE_W, abs_tol=0.01)
    assert math.isclose(bb.zlen, BASE_T + WALL_H, abs_tol=0.01)


def test_volume_and_mass_sanity():
    """Volume must sit between (plates - holes) and the full bounding box.

    The gusset adds material back, so the true volume is strictly greater
    than the two plates minus all the drilled holes.
    """
    solid = build_bracket()
    vol_cm3 = solid.val().Volume() / 1000.0
    box_cm3 = (BASE_L * BASE_W * (BASE_T + WALL_H)) / 1000.0
    plates_cm3 = (BASE_L * BASE_W * BASE_T + WALL_T * BASE_W * WALL_H) / 1000.0
    holes_cm3 = (
        4 * math.pi * (M4_HOLE_D / 2.0) ** 2 * BASE_T
        + math.pi * (MOTOR_BORE_D / 2.0) ** 2 * WALL_T
        + 4 * math.pi * (M3_HOLE_D / 2.0) ** 2 * WALL_T
    ) / 1000.0
    lower = plates_cm3 - holes_cm3  # gusset adds material -> vol > lower
    assert lower < vol_cm3 < box_cm3, (
        f"volume {vol_cm3:.3f} cm3 not in ({lower:.3f}, {box_cm3:.3f})"
    )
    mass_g = vol_cm3 * AL_6061_T6_DENSITY
    assert 20.0 < mass_g < 500.0  # sane aluminum bracket mass


def test_all_nine_holes_present():
    """4x M4 + 1 bore + 4x M3 == 9 cylindrical hole walls."""
    solid = build_bracket()
    assert count_cylindrical_faces(solid) == 9


def test_gusset_present():
    """A point inside the rib region must be solid material."""
    solid = build_bracket()
    # Rib spans x:[8,38], y:[27,33], z:[8,38]; pick a point well inside.
    probe = cq.Vector(20.0, 30.0, 20.0)
    assert solid.val().isInside(probe, 1e-6, True), "gusset rib is missing"


def test_exported_files_exist_and_load():
    import design_bracket

    design_bracket.main()

    assert os.path.exists(STEP_FILE), "STEP file must be generated"
    assert os.path.exists(STL_FILE), "STL file must be generated"
    assert os.path.exists(METRICS_FILE), "metrics JSON must be generated"
    assert os.path.exists(PREVIEW_FILE), "preview PNG must be generated"
    assert os.path.getsize(STEP_FILE) > 1000
    assert os.path.getsize(STL_FILE) > 1000

    # STEP reloads as a valid solid with matching volume
    reloaded = cq.importers.importStep(STEP_FILE)
    assert reloaded.val().isValid()
    original_vol = build_bracket().val().Volume()
    assert math.isclose(reloaded.val().Volume(), original_vol, rel_tol=1e-6)

    # STL loads as a watertight mesh
    mesh = trimesh.load(STL_FILE)
    assert mesh.is_watertight, "STL mesh must be watertight (manufacturable)"
    assert len(mesh.faces) > 100
    assert math.isclose(
        mesh.volume, original_vol, rel_tol=0.02
    ), "STL mesh volume must match the BRep volume within 2%"


def test_trimesh_point_checks():
    """Holes must be hollow (points outside), solid regions must be solid."""
    import design_bracket

    design_bracket.main()
    mesh = trimesh.load(STL_FILE)
    assert mesh.is_watertight

    inside = mesh.contains
    # --- Points that must be SOLID (inside the material) -------------------
    solid_points = [
        [40.0, 30.0, 4.0],   # middle of the base plate
        [4.0, 30.0, 50.0],   # upper part of the wall
        [20.0, 30.0, 20.0],  # inside the gusset rib
    ]
    for p in solid_points:
        assert inside(p).any(), f"expected solid at {p}"

    # --- Points that must be HOLLOW (inside a drilled hole) ----------------
    hollow_points = [
        [M4_POSITIONS[0][0], M4_POSITIONS[0][1], 4.0],  # centre of an M4 hole
        [4.0, WALL_CY, WALL_CZ],                          # centre of the 20mm bore
        [4.0, M3_POSITIONS[0][0], M3_POSITIONS[0][1]],    # centre of an M3 hole
    ]
    for p in hollow_points:
        assert not inside(p).any(), f"expected hollow (hole) at {p}"


def test_metrics_json():
    import design_bracket

    design_bracket.main()
    with open(METRICS_FILE, encoding="utf-8") as fh:
        metrics = json.load(fh)
    assert metrics["is_valid"] is True
    assert metrics["material"] == "Aluminum 6061-T6"
    assert metrics["density_g_per_cm3"] == AL_6061_T6_DENSITY
    assert metrics["volume_cm3"] > 0
    assert metrics["surface_area_cm2"] > 0
    assert metrics["hole_count"] == 9
    assert math.isclose(
        metrics["mass_g"],
        metrics["volume_cm3"] * AL_6061_T6_DENSITY,
        rel_tol=0.01,
    )
    bb = metrics["bounding_box_mm"]
    assert math.isclose(bb["x"], BASE_L, abs_tol=0.01)
    assert math.isclose(bb["y"], BASE_W, abs_tol=0.01)
    assert math.isclose(bb["z"], BASE_T + WALL_H, abs_tol=0.01)
