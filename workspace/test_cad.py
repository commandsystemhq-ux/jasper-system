"""Pytest suite for the JASPER L-Bracket CAD design (piece 3.3)."""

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
    METRICS_FILE,
    PREVIEW_FILE,
    STEP_FILE,
    STL_FILE,
    WALL_H,
    build_bracket,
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
    """L-bracket volume must be less than the full bounding box and
    more than the two plates alone (gusset adds material)."""
    solid = build_bracket()
    vol_cm3 = solid.val().Volume() / 1000.0
    box_cm3 = (BASE_L * BASE_W * (BASE_T + WALL_H)) / 1000.0
    plates_cm3 = (BASE_L * BASE_W * BASE_T + 8 * BASE_W * WALL_H) / 1000.0
    assert plates_cm3 < vol_cm3 < box_cm3
    mass_g = vol_cm3 * AL_6061_T6_DENSITY
    assert 20.0 < mass_g < 500.0  # sane aluminum bracket mass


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
    # both volumes are in mm^3
    assert math.isclose(
        mesh.volume, original_vol, rel_tol=0.02
    ), "STL mesh volume must match the BRep volume within 2%"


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
    assert math.isclose(
        metrics["mass_g"],
        metrics["volume_cm3"] * AL_6061_T6_DENSITY,
        rel_tol=0.01,
    )
    bb = metrics["bounding_box_mm"]
    assert math.isclose(bb["x"], BASE_L, abs_tol=0.01)
    assert math.isclose(bb["y"], BASE_W, abs_tol=0.01)
    assert math.isclose(bb["z"], BASE_T + WALL_H, abs_tol=0.01)
