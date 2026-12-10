"""Pytest for the MuJoCo robot-arm simulation (piece 3.2)."""

import numpy as np

from sim_robot_arm import (
    Q_TARGET,
    TORQUE_LIMIT,
    run_simulation,
)


def test_arm_reaches_target_pose():
    _, _, _, _, _, m = run_simulation()
    assert m["shoulder_error_deg"] < 1.0
    assert m["elbow_error_deg"] < 1.0


def test_torque_within_motor_limits():
    _, _, _, _, tau, m = run_simulation()
    assert m["max_shoulder_torque_Nm"] <= TORQUE_LIMIT + 1e-6
    assert m["max_elbow_torque_Nm"] <= TORQUE_LIMIT + 1e-6
    assert np.all(np.abs(tau) <= TORQUE_LIMIT + 1e-6)


def test_metrics_are_physical():
    _, _, t, q, _, m = run_simulation()
    assert m["energy_consumed_J"] > 0.0
    assert t[-1] == np.round(3.0, 6)
    assert m["payload_mass_kg"] == 2.0
    # final pose close to target in radians too
    assert abs(q[-1][0] - Q_TARGET[0]) < 0.02
    assert abs(q[-1][1] - Q_TARGET[1]) < 0.02
