"""
JASPER - Phase 3: Real physics battery simulation
==================================================
Doyle-Fuller-Newman (DFN) model via PyBaMM with lumped thermal,
discharging at 2C until 2.5 V. Prints real computed numbers and
saves a two-panel plot (voltage + temperature vs time) to battery_sim.png.
"""

import matplotlib

matplotlib.use("Agg")  # headless backend (no display in sandbox)
import matplotlib.pyplot as plt
import pybamm

# ----------------------------------------------------------------------
# 1) Model: DFN with lumped (single-node) thermal
# ----------------------------------------------------------------------
model = pybamm.lithium_ion.DFN({"thermal": "lumped"})

# ----------------------------------------------------------------------
# 2) Experiment: fast discharge at 2C until 2.5 V
# ----------------------------------------------------------------------
experiment = pybamm.Experiment(["Discharge at 2C until 2.5 V"])

sim = pybamm.Simulation(model, experiment=experiment)
sim.solve()
sol = sim.solution

# ----------------------------------------------------------------------
# 3) Extract real numbers
# ----------------------------------------------------------------------
import numpy as np

# PyBaMM >= 26: variables are ProcessedVariables — call them with a time grid
t_s = np.linspace(0.0, float(sol.t[-1]), 500)
voltage = np.asarray(sol["Terminal voltage [V]"](t_s)).ravel()
temp_k = np.asarray(sol["Volume-averaged cell temperature [K]"](t_s)).ravel()

duration_min = t_s[-1] / 60.0
v_min = float(voltage.min())
v_max = float(voltage.max())
t_max_k = float(temp_k.max())
t_max_c = t_max_k - 273.15
t0_c = float(temp_k[0]) - 273.15

print("=" * 55)
print("  DFN BATTERY SIMULATION RESULTS (PyBaMM, real physics)")
print("=" * 55)
print(f"Discharge duration      : {duration_min:8.2f} minutes  ({t_s[-1]:.0f} s)")
print(f"Max terminal voltage    : {v_max:8.4f} V")
print(f"Min terminal voltage    : {v_min:8.4f} V  (cutoff)")
print(f"Initial temperature     : {t0_c:8.2f} C  ({float(temp_k[0]):.2f} K)")
print(f"Max cell temperature    : {t_max_k:8.2f} K  = {t_max_c:.2f} C")
print("=" * 55)

# ----------------------------------------------------------------------
# 4) Plot: voltage + temperature vs time, side by side
# ----------------------------------------------------------------------
t_min = t_s / 60.0
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))

ax1.plot(t_min, voltage, color="#1f77b4", lw=2)
ax1.axhline(2.5, color="red", ls="--", lw=1, label="Cutoff 2.5 V")
ax1.set_xlabel("Time (min)")
ax1.set_ylabel("Terminal voltage (V)")
ax1.set_title("Discharge at 2C — Voltage")
ax1.legend()
ax1.grid(alpha=0.3)

ax2.plot(t_min, temp_k - 273.15, color="#d62728", lw=2)
ax2.set_xlabel("Time (min)")
ax2.set_ylabel("Cell temperature (°C)")
ax2.set_title("Discharge at 2C — Temperature (lumped thermal)")
ax2.grid(alpha=0.3)

fig.suptitle(
    f"DFN battery @ 2C — {duration_min:.1f} min, "
    f"V: {v_max:.2f}→{v_min:.2f} V, T_max: {t_max_c:.1f} °C",
    fontsize=12,
)
fig.tight_layout()
fig.savefig("battery_sim.png", dpi=150)
print("Saved plot -> battery_sim.png")
