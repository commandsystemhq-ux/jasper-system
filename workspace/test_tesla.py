"""test_tesla.py — Unit tests for tesla_optimizer."""

import json
import os

import pytest

from tesla_optimizer import (
    DIM_VARIANTS,
    MATERIALS,
    MIN_SF,
    build_bracket_v2,
    compute_section_modulus,
    run_optimization,
    score_design,
)


class TestBuildBracket:
    def test_returns_workplane(self):
        import cadquery as cq

        w = build_bracket_v2(5.0, 5.0, 20.0, 5.0)
        assert isinstance(w, cq.Workplane)

    def test_volume_positive(self):
        w = build_bracket_v2(5.0, 5.0, 20.0, 5.0)
        vol = w.val().Volume()
        assert vol > 0

    def test_volume_reasonable(self):
        """Volume should be between 5000 and 200000 mm³ for reasonable dims."""
        w = build_bracket_v2(5.0, 5.0, 20.0, 5.0)
        vol = w.val().Volume()
        assert 5000 < vol < 200000

    def test_different_thicknesses_different_volumes(self):
        w1 = build_bracket_v2(4.0, 4.0, 15.0, 4.0)
        w2 = build_bracket_v2(8.0, 8.0, 25.0, 8.0)
        assert w2.val().Volume() > w1.val().Volume()


class TestSectionModulus:
    def test_positive(self):
        S = compute_section_modulus(5.0, 5.0, 20.0, 5.0)
        assert S > 0

    def test_thicker_wall_higher_S(self):
        S1 = compute_section_modulus(5.0, 4.0, 20.0, 5.0)
        S2 = compute_section_modulus(5.0, 8.0, 20.0, 5.0)
        assert S2 > S1


class TestScore:
    def test_higher_sf_higher_score(self):
        s1 = score_design(100.0, 2.0, 1.0)
        s2 = score_design(100.0, 5.0, 1.0)
        assert s2 > s1

    def test_zero_mass_returns_zero(self):
        assert score_design(0.0, 5.0, 1.0) == 0.0


class TestOptimization:
    @pytest.fixture(scope="class")
    def results(self):
        return run_optimization()

    def test_60_designs(self, results):
        assert len(results) == 60

    def test_all_have_mass(self, results):
        for r in results:
            assert r.mass_g > 0

    def test_all_have_stress(self, results):
        for r in results:
            assert r.stress_MPa > 0

    def test_sf_consistent(self, results):
        for r in results:
            assert r.safety_factor > 0

    def test_passed_flag(self, results):
        for r in results:
            assert r.passed == (r.safety_factor >= MIN_SF)

    def test_results_json_written(self, results):
        assert os.path.exists("tesla_results.json")
        with open("tesla_results.json") as f:
            data = json.load(f)
        assert len(data) == 60


class TestConstants:
    def test_15_dim_variants(self):
        assert len(DIM_VARIANTS) == 15

    def test_4_materials(self):
        assert len(MATERIALS) == 4

    def test_materials_have_required_keys(self):
        for m in MATERIALS:
            assert "density_g_cm3" in m
            assert "yield_MPa" in m
            assert "cost_rel" in m
