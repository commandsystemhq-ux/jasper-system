"""Unit tests for calculator_energy.py"""
import pytest

from calculator_energy import C, reactor_energy


def test_energy_one_kg():
    assert reactor_energy(1.0) == pytest.approx(C ** 2)


def test_energy_zero_mass():
    assert reactor_energy(0.0) == 0.0


def test_energy_two_kg():
    assert reactor_energy(2.0) == pytest.approx(2 * C ** 2)


def test_negative_mass_raises():
    with pytest.raises(ValueError):
        reactor_energy(-1.0)
