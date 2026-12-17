"""Pytest gate for the SOVEREIGN OMNI-SOLVER TITAN DIRECTIVE.

Validates:
  * the dynamic plugin registry + register_omni_plugin decorator contract
  * every built-in adapter cross-validates within tolerance (dual-engine)
  * the semantic entropy guard behaves correctly
  * the master pipeline produces workspace/omni_simulation_master_report.json
    with stress tensors, thermal dissipation curves, and safety factors
"""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from jasper_core.omni_solver_matrix import (  # noqa: E402
    REPORT_PATH,
    BaseSimulatorPlugin,
    OmniSolverMatrix,
    get_omni_plugin,
    list_omni_plugins,
    register_omni_plugin,
    semantic_entropy_guard,
)

WORKSPACE = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "workspace"))


def test_registry_contains_all_five_builtins():
    plugins = list_omni_plugins()
    for expected in ("cad_open_cascade", "structural_fem", "cfd_flow",
                     "multibody_dynamics", "circuit_spice", "arc_reactor_thermal"):
        assert expected in plugins


def test_decorator_rejects_non_plugin():
    with pytest.raises(TypeError):
        @register_omni_plugin("bad")
        class NotAPlugin:  # type: ignore
            pass


def test_decorator_rejects_incomplete_plugin():
    with pytest.raises(TypeError):
        @register_omni_plugin("incomplete")
        class Incomplete(BaseSimulatorPlugin):
            def initialize(self, params):
                return {}


def test_unknown_plugin_raises():
    with pytest.raises(KeyError):
        get_omni_plugin("does_not_exist")


def test_semantic_entropy_guard_bands():
    conf, ent, warn = semantic_entropy_guard(0.001, 0.05)
    assert conf == "high" and warn is False and ent < 0.5
    conf, ent, warn = semantic_entropy_guard(0.04, 0.05)
    assert conf == "medium" and warn is False
    conf, ent, warn = semantic_entropy_guard(0.2, 0.05)
    assert conf == "low" and warn is True and ent == 1.0


def test_structural_fem_tension_cross_validation():
    p = get_omni_plugin("structural_fem")
    params = {"mode": "tension", "E_Pa": 2.1e11, "nu": 0.3, "pressure_Pa": 1.0e6,
              "yield_Pa": 9.0e8, "length_m": 0.3, "width_m": 0.15,
              "thickness_m": 0.005, "nx": 12, "ny": 8, "tolerance": 0.05}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert vr.passed
    assert vr.relative_error < 0.05
    assert res["safety_factor"] > 1.0


def test_structural_fem_thermal_cross_validation():
    p = get_omni_plugin("structural_fem")
    params = {"mode": "thermal", "E_Pa": 1.14e11, "nu": 0.3, "alpha": 8.6e-6,
              "delta_T_K": 500.0, "yield_Pa": 9.0e8,
              "length_m": 0.1, "width_m": 0.1, "thickness_m": 0.02,
              "nx": 10, "ny": 6, "tolerance": 0.05}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert vr.passed
    assert res["thermal_stress_Pa" if "thermal_stress_Pa" in res else "sigma_xx_Pa"] > 0


def test_cfd_panel_method_cross_validation():
    p = get_omni_plugin("cfd_flow")
    params = {"U_mps": 30.0, "radius_m": 0.04, "length_m": 0.3,
              "rho_kg_m3": 1.225, "mu_Pa_s": 1.8e-5, "n_panels": 96,
              "cooling_Re": 2.0e5, "cooling_rel_rough": 1.0e-3,
              "cooling_L_over_D": 10.0, "tolerance": 0.05}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert vr.passed
    assert res["drag_N"] > 0.0
    assert res["f_colebrook"] > 0.0


def test_multibody_mujoco_vs_analytic():
    p = get_omni_plugin("multibody_dynamics")
    params = {"m1_kg": 2.0, "m2_kg": 1.0, "l1_m": 0.4, "l2_m": 0.3,
              "q1_rad": 0.8, "q2_rad": -0.5, "tau_Nm": [15.0, -8.0],
              "tolerance": 1e-4}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert vr.passed
    assert vr.relative_error < 1e-4


def test_circuit_mna_vs_analytic():
    p = get_omni_plugin("circuit_spice")
    params = {"V0": 10.0, "R_ohm": 10.0, "L_H": 0.1, "C_F": 1.0e-6,
              "dt": 1.0e-5, "t_end": 0.2, "tolerance": 1e-3}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert vr.passed
    assert res["arc_energy_J_numeric"] > 0.0


def test_arc_reactor_thermal_plugin():
    p = get_omni_plugin("arc_reactor_thermal")
    params = {"m_kg": 0.5, "c_J_kgK": 500.0, "h_W_m2K": 100.0, "A_m2": 0.05,
              "T0_K": 800.0, "Tamb_K": 300.0, "dt": 0.5, "t_end": 300.0,
              "E_Pa": 1.14e11, "alpha": 8.6e-6, "nu": 0.3, "yield_Pa": 9.0e8,
              "tolerance": 1e-3}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert vr.passed
    assert len(res["thermal_curve"]["t_s"]) > 5
    assert res["safety_factor"] > 0.0


def test_cad_adapter_on_real_asset():
    stl = os.path.join(WORKSPACE, "titan_gauntlet.stl")
    if not os.path.exists(stl):
        pytest.skip("titan_gauntlet.stl not present")
    p = get_omni_plugin("cad_open_cascade")
    params = {"asset_path": stl, "density_kg_m3": 7850.0,
              "max_volume_points": 2500, "tolerance": 0.08}
    res = p.solve(params)
    vr = p.validate(res, params)
    assert res["watertight"] is True
    assert vr.passed
    extracted = p.extract_results(params)
    assert extracted["volume_tets"] > 100
    assert extracted["surface_tris"] > 1000


def test_master_pipeline_report():
    if not all(os.path.exists(os.path.join(WORKSPACE, f))
               for f in ("titan_helmet.stl", "arc_reactor_core.stl", "titan_gauntlet.stl")):
        pytest.skip("Titan STL assets not present")
    matrix = OmniSolverMatrix(max_refinements=2)
    report = matrix.run_master_pipeline()
    assert os.path.exists(REPORT_PATH)
    with open(REPORT_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["overall"]["all_passed"] is True
    assert len(data["cad_assets"]) == 3
    assert all(a["watertight"] for a in data["cad_assets"])
    mp = data["multi_physics"]
    assert "arc_reactor_thermal_structural" in mp
    assert mp["arc_reactor_thermal_structural"]["thermal_curve"]["T_K"]
    assert mp["arc_reactor_thermal_structural"]["safety_factor"] > 0
    assert mp["gauntlet_aero_structural"]["drag_N"] > 0
    assert mp["helmet_structural"]["safety_factor"] > 0
    assert mp["arc_reactor_power_loop"]["arc_energy_J_numeric"] > 0
    # every simulation carries a dual-engine verdict
    for sim in data["simulations"]:
        assert sim["ground_truth"] != 0 or sim["simulated"] != 0
        assert sim["confidence"] in ("high", "medium", "low")
