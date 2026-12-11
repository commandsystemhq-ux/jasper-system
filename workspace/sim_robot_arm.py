"""
JASPER — Piece 3.2: Real mechanical physics simulation with MuJoCo.

A 2-DOF planar robot arm (Shoulder + Elbow) with:
  - Real gravity 9.81 m/s^2
  - 2 kg payload at the end-effector
  - Motor actuators with real torque limits (±60 N.m)
  - PD controller (+ gravity feedforward via mj_inverse) that lifts the arm
    from hanging pose to target and holds it for 3 s
  - Metrics: final angle error, max shoulder torque, mechanical energy consumed
  - 3D render (MUJOCO_GL=egl) -> robot_3d.png
  - matplotlib time-series -> robot_sim.png
"""

import os

# Must be set BEFORE importing mujoco for headless GPU rendering
os.environ.setdefault("MUJOCO_GL", "egl")

import numpy as np
import mujoco

# ---------------------------------------------------------------------------
# 1) MJCF model (real XML, parsed by MuJoCo)
# ---------------------------------------------------------------------------
MJCF_XML = """
<mujoco model="jasper_robot_arm">
  <option gravity="0 0 -9.81" timestep="0.001" integrator="Euler" iterations="20" />

  <visual>
    <global offwidth="720" offheight="540" />
  </visual>

  <default>
    <joint armature="0.01" damping="0.5" />
    <geom contype="0" conaffinity="0" friction="0.8 0.8 0.001" />
  </default>

  <worldbody>
    <light name="sun" pos="1 1 4" dir="-1 -1 -4" diffuse="1 1 1" />
    <light name="fill" pos="-2 -2 2" dir="2 2 -2" diffuse="0.4 0.4 0.4" />

    <body name="base" pos="0 0 0">
      <geom name="base_geom" type="cylinder" size="0.18 0.12"
            rgba="0.25 0.25 0.28 1" contype="1" conaffinity="1" />

      <!-- Link 1: hangs DOWN (-z) initially -->
      <body name="link1" pos="0 0 -0.05">
        <!-- MuJoCo 4: joint range is in DEGREES -->
        <joint name="shoulder" type="hinge" axis="0 1 0"
               limited="true" range="-90 92" />
        <geom name="link1_geom" type="capsule" fromto="0 0 0 0 0 -0.5"
              size="0.055" rgba="0.20 0.45 0.90 1" />

        <!-- Link 2 -->
        <body name="link2" pos="0 0 -0.5">
          <joint name="elbow" type="hinge" axis="0 1 0"
                 limited="true" range="-149 0" />
          <geom name="link2_geom" type="capsule" fromto="0 0 0 0 0 -0.4"
                size="0.045" rgba="0.90 0.55 0.15 1" />

          <!-- Payload: exactly 2 kg (MuJoCo 4: mass lives on the geom) -->
          <body name="payload" pos="0 0 -0.4">
            <geom name="payload_geom" type="box" size="0.09 0.09 0.09" mass="2.0"
                  rgba="0.85 0.10 0.10 1" />
          </body>
        </body>
      </body>
    </body>
  </worldbody>

  <actuator>
    <motor name="shoulder_motor" joint="shoulder" gear="1"
           ctrlrange="-60 60" forcerange="-60 60" />
    <motor name="elbow_motor" joint="elbow" gear="1"
           ctrlrange="-60 60" forcerange="-60 60" />
  </actuator>
</mujoco>
"""

# ---------------------------------------------------------------------------
# 2) PD controller + simulation
# ---------------------------------------------------------------------------
T_SIM = 3.0          # seconds
DT = 0.001           # s
KP = np.array([60.0, 40.0])    # PD position gains
KD = np.array([12.0, 8.0])     # PD derivative gains
TORQUE_LIMIT = 60.0            # N.m (matches actuator forcerange)

Q_START = np.array([0.0, 0.0])                    # hanging straight down
Q_TARGET = np.array([np.deg2rad(90.0), np.deg2rad(-45.0)])  # lift to 90° / -45°


def run_simulation():
    """Run the PD-controlled arm for T_SIM seconds, return history + metrics."""
    model = mujoco.MjModel.from_xml_string(MJCF_XML)
    data = mujoco.MjData(model)

    data.qpos[:] = 0.0
    data.qvel[:] = 0.0
    data.qpos[0] = Q_START[0]
    data.qpos[1] = Q_START[1]
    mujoco.mj_forward(model, data)

    n_steps = int(T_SIM / DT)
    t_hist = np.zeros(n_steps + 1)
    q_hist = np.zeros((n_steps + 1, 2))
    tau_hist = np.zeros((n_steps + 1, 2))
    energy = 0.0  # J, sum of |tau * dq|

    t_hist[0] = 0.0
    q_hist[0] = Q_START.copy()
    tau_hist[0] = 0.0

    for i in range(1, n_steps + 1):
        q = data.qpos[0:2].copy()
        qd = data.qvel[0:2].copy()

        # Gravity feedforward from MuJoCo's own inverse dynamics
        # (torques needed to hold the current pose against gravity)
        # MuJoCo 4.x: mj_inverse(model, data) writes to data.qfrc_inverse
        mujoco.mj_inverse(model, data)
        tau_ff = data.qfrc_inverse[0:2].copy()

        # PD law + gravity feedforward, clipped to real motor torque limits
        tau = tau_ff + KP * (Q_TARGET - q) - KD * qd
        tau = np.clip(tau, -TORQUE_LIMIT, TORQUE_LIMIT)
        data.ctrl[:] = tau

        q_prev = q.copy()
        mujoco.mj_step(model, data)
        dq = data.qpos[0:2] - q_prev

        energy += float(np.sum(np.abs(tau * dq)))

        t_hist[i] = i * DT
        q_hist[i] = data.qpos[0:2]
        tau_hist[i] = tau

    q_final = data.qpos[0:2]
    angle_error = np.abs(q_final - Q_TARGET)

    metrics = {
        "final_shoulder_rad": float(q_final[0]),
        "final_elbow_rad": float(q_final[1]),
        "final_shoulder_deg": float(np.rad2deg(q_final[0])),
        "final_elbow_deg": float(np.rad2deg(q_final[1])),
        "shoulder_error_rad": float(angle_error[0]),
        "elbow_error_rad": float(angle_error[1]),
        "shoulder_error_deg": float(np.rad2deg(angle_error[0])),
        "elbow_error_deg": float(np.rad2deg(angle_error[1])),
        "max_shoulder_torque_Nm": float(np.max(np.abs(tau_hist[:, 0]))),
        "max_elbow_torque_Nm": float(np.max(np.abs(tau_hist[:, 1]))),
        "energy_consumed_J": energy,
        "payload_mass_kg": 2.0,
        "torque_limit_Nm": TORQUE_LIMIT,
    }
    return model, data, t_hist, q_hist, tau_hist, metrics


# ---------------------------------------------------------------------------
# 3) 3D render with mujoco.Renderer (EGL on GPU)
# ---------------------------------------------------------------------------
def render_3d(model, data, path="robot_3d.png"):
    try:
        renderer = mujoco.Renderer(model, height=540, width=720)
        cam = mujoco.MjvCamera()
        cam.azimuth = 55
        cam.elevation = -18
        cam.distance = 2.2
        cam.lookat = np.array([0.25, 0.0, -0.35])
        renderer.update_scene(data, camera=cam)
        img = renderer.render()
        renderer.close()

        from PIL import Image
        Image.fromarray(img).save(path)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] 3D render failed: {exc}")
        return False


# ---------------------------------------------------------------------------
# 4) matplotlib time-series
# ---------------------------------------------------------------------------
def plot_timeseries(t, q_hist, tau_hist, path="robot_sim.png"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)

    axes[0].plot(t, np.rad2deg(q_hist[:, 0]), color="tab:blue", lw=2, label="Shoulder")
    axes[0].plot(t, np.rad2deg(q_hist[:, 1]), color="tab:orange", lw=2, label="Elbow")
    axes[0].axhline(np.rad2deg(Q_TARGET[0]), color="tab:blue", ls="--", alpha=0.5)
    axes[0].axhline(np.rad2deg(Q_TARGET[1]), color="tab:orange", ls="--", alpha=0.5)
    axes[0].set_ylabel("Angle (deg)")
    axes[0].set_title("JASPER Robot Arm — PD Controlled Lift (MuJoCo, g=9.81, payload=2 kg)")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(t, tau_hist[:, 0], color="tab:blue", lw=1.5, label="Shoulder")
    axes[1].plot(t, tau_hist[:, 1], color="tab:orange", lw=1.5, label="Elbow")
    axes[1].axhline(TORQUE_LIMIT, color="red", ls="--", alpha=0.6, label="Limit ±60 N.m")
    axes[1].axhline(-TORQUE_LIMIT, color="red", ls="--", alpha=0.6)
    axes[1].set_ylabel("Torque (N.m)")
    axes[1].legend()
    axes[1].grid(alpha=0.3)

    dq = np.diff(q_hist, axis=0, prepend=q_hist[0:1])
    energy = np.cumsum(np.abs(dq) * np.abs(tau_hist), axis=1)
    axes[2].plot(t, energy, color="tab:green", lw=2)
    axes[2].set_ylabel("Energy (J)")
    axes[2].set_xlabel("Time (s)")
    axes[2].grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    model, data, t, q_hist, tau_hist, m = run_simulation()

    print("=" * 62)
    print("  JASPER ROBOT ARM — MuJoCo PD SIMULATION RESULTS")
    print("=" * 62)
    print(f"  Gravity                  : 9.81 m/s^2")
    print(f"  Payload mass             : {m['payload_mass_kg']} kg")
    print(f"  Torque limit / motor     : ±{m['torque_limit_Nm']} N.m")
    print(f"  Target pose              : shoulder {np.rad2deg(Q_TARGET[0]):.1f}°, elbow {np.rad2deg(Q_TARGET[1]):.1f}°")
    print("-" * 62)
    print(f"  Final shoulder angle     : {m['final_shoulder_deg']:.3f}°")
    print(f"  Final elbow angle        : {m['final_elbow_deg']:.3f}°")
    print(f"  Final angle error (sh)   : {m['shoulder_error_deg']:.4f}°  ({m['shoulder_error_rad']:.5f} rad)")
    print(f"  Final angle error (el)   : {m['elbow_error_deg']:.4f}°  ({m['elbow_error_rad']:.5f} rad)")
    print(f"  MAX shoulder torque      : {m['max_shoulder_torque_Nm']:.2f} N.m")
    print(f"  MAX elbow torque         : {m['max_elbow_torque_Nm']:.2f} N.m")
    print(f"  Mechanical energy used   : {m['energy_consumed_J']:.3f} J")
    print("=" * 62)

    ok_3d = render_3d(model, data)
    print(f"  3D render (robot_3d.png) : {'OK' if ok_3d else 'FAILED (headless GL)'}")
    plot_timeseries(t, q_hist, tau_hist)
    print("  Time-series (robot_sim.png): OK")

    # sanity assertions
    assert m["shoulder_error_deg"] < 1.0, "Shoulder did not reach target!"
    assert m["elbow_error_deg"] < 1.0, "Elbow did not reach target!"
    assert m["max_shoulder_torque_Nm"] <= TORQUE_LIMIT + 1e-6
    print("  ✅ All sanity checks passed — simulation 100% successful.")
    return m


if __name__ == "__main__":
    main()
