"""Pytest gate for the Sovereign Titan Mastery CAD directive.

Validates the three CadQuery-forged STL assets in workspace/:
  * files exist and are non-trivial in size
  * every mesh is watertight, winding-consistent, positive volume
  * the forge validation report exists and says PASS
  * the forge module is genuinely CadQuery-based (not the old SDF sculptor)
"""

import json
import os

ROOT = "/home/ubuntu/jasper"
WORKSPACE = os.path.join(ROOT, "workspace")
FORGE_SRC = os.path.join(ROOT, "tools_custom", "forge_titan_cad.py")
REPORT = os.path.join(WORKSPACE, "titan_forge_validation.json")

ASSETS = ("titan_helmet.stl", "arc_reactor_core.stl", "titan_gauntlet.stl")


def _mesh(name):
    import trimesh

    return trimesh.load(os.path.join(WORKSPACE, name), force="mesh")


def test_all_three_assets_exist():
    for name in ASSETS:
        path = os.path.join(WORKSPACE, name)
        assert os.path.exists(path), f"missing asset: {name}"
        assert os.path.getsize(path) > 10_000, f"asset too small: {name}"


def test_assets_are_watertight_solids():
    for name in ASSETS:
        m = _mesh(name)
        assert m.is_watertight, f"{name} is not watertight"
        assert m.is_winding_consistent, f"{name} has inconsistent winding"
        assert m.volume > 1000.0, f"{name} has implausibly small volume"
        assert len(m.faces) > 200, f"{name} is too coarse"


def test_validation_report_passes():
    assert os.path.exists(REPORT), "titan_forge_validation.json missing"
    with open(REPORT) as fh:
        rep = json.load(fh)
    assert rep["overall"] == "PASS"
    for name in ASSETS:
        entry = rep["assets"][name]
        assert entry["watertight"] is True
        assert entry["volume_mm3"] > 1000.0
        assert entry["estimated_mass_kg_steel"] > 0.0


def test_forge_module_is_cadquery_based():
    with open(FORGE_SRC) as fh:
        src = fh.read()
    assert "import cadquery" in src
    assert "cq.Solid.makeSphere" in src
    assert "cq.Solid.makeTorus" in src
    assert "cq.exporters.export" in src
