import os, json
import numpy as np
import trimesh
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

WORKSPACE = "/kaggle/working/jasper/workspace"

def crash_test_stl(stl_filename: str = "best_bracket.stl", drop_height_m: float = 2.0, impact_speed_mps: float = 0.0, density_g_cm3: float = 2.70, yield_mpa: float = 276.0) -> str:
    """
    غرفة التحطيم الفيزيائية: تختبر سقوط وصدمة أي تصميم 3D (STL) في محاكي فيزياء حقيقي
    وترجع أقصى قوة صدمة بالنيوتن، الـ G-Force، الإجهاد، وحكم النجاة أو الكسر.
    """
    path = stl_filename if os.path.isabs(stl_filename) else os.path.join(WORKSPACE, stl_filename)
    if not os.path.exists(path):
        return json.dumps({"error": f"الملف غير موجود: {path}"}, ensure_ascii=False)

    mesh = trimesh.load(path)
    vol_cm3 = abs(float(mesh.volume)) / 1000.0
    mass_kg = max(0.02, (vol_cm3 * density_g_cm3) / 1000.0)
    inertia_diag = np.maximum(np.abs(np.diag(mesh.moment_inertia)) * (density_g_cm3 * 1e-6), 1e-6)
    extents_mm = mesh.bounding_box.extents
    min_area_mm2 = max(25.0, float(min(extents_mm[0]*extents_mm[1], extents_mm[1]*extents_mm[2], extents_mm[0]*extents_mm[2])) * 0.25)

    times, heights, forces_n = [], [], []
    engine_used = "MuJoCo 4.1"

    try:
        import pybullet as p
        engine_used = "PyBullet"
        cid = p.connect(p.DIRECT)
        p.setGravity(0, 0, -9.81, physicsClientId=cid)
        p.setTimeStep(1.0 / 1000.0, physicsClientId=cid)
        plane_col = p.createCollisionShape(p.GEOM_PLANE, physicsClientId=cid)
        p.createMultiBody(0, plane_col, physicsClientId=cid)
        col_id = p.createCollisionShape(p.GEOM_MESH, fileName=path, meshScale=[0.001, 0.001, 0.001], physicsClientId=cid)
        body_id = p.createMultiBody(baseMass=mass_kg, baseCollisionShapeIndex=col_id, basePosition=[0, 0, drop_height_m], physicsClientId=cid)
        p.changeDynamics(body_id, -1, restitution=0.35, lateralFriction=0.5, physicsClientId=cid)
        if impact_speed_mps > 0:
            p.resetBaseVelocity(body_id, [0, 0, -abs(impact_speed_mps)], [0, 0, 0], physicsClientId=cid)
        for step in range(1200):
            p.stepSimulation(physicsClientId=cid)
            pos, _ = p.getBasePositionAndOrientation(body_id, physicsClientId=cid)
            cps = p.getContactPoints(bodyA=body_id, physicsClientId=cid)
            fn = sum(c[9] for c in cps)
            times.append(step * 0.001)
            heights.append(max(0.0, pos[2]))
            forces_n.append(fn)
        p.disconnect(cid)
    except Exception:
        import mujoco
        engine_used = f"MuJoCo {mujoco.__version__}"
        xml = f"""
        <mujoco>
          <option timestep="0.0005" gravity="0 0 -9.81"/>
          <asset><mesh name="part_mesh" file="{os.path.abspath(path)}" scale="0.001 0.001 0.001"/></asset>
          <worldbody>
            <geom name="floor" type="plane" size="5 5 0.1" solref="0.004 1"/>
            <body name="part" pos="0 0 {drop_height_m}">
              <freejoint/>
              <inertial pos="0 0 0" mass="{mass_kg:.5f}" diaginertia="{inertia_diag[0]:.6e} {inertia_diag[1]:.6e} {inertia_diag[2]:.6e}"/>
              <geom type="mesh" mesh="part_mesh" solref="0.004 1"/>
            </body>
          </worldbody>
        </mujoco>
        """
        m = mujoco.MjModel.from_xml_string(xml)
        d = mujoco.MjData(m)
        if impact_speed_mps > 0:
            d.qvel[2] = -abs(impact_speed_mps)
        f6 = np.zeros(6)
        for step in range(2200):
            mujoco.mj_step(m, d)
            fn = 0.0
            for ci in range(d.ncon):
                mujoco.mj_contactForce(m, d, ci, f6)
                fn += abs(float(f6[0]))
            if step % 2 == 0:
                times.append(step * 0.0005)
                heights.append(max(0.0, float(d.qpos[2])))
                forces_n.append(fn)

    peak_force_n = round(float(max(forces_n) if forces_n else 0.0), 2)
    peak_g = round(peak_force_n / (mass_kg * 9.81), 1)
    peak_stress_mpa = round(peak_force_n / min_area_mm2, 2)
    sf = round(yield_mpa / max(peak_stress_mpa, 0.1), 2)
    verdict = "PASS (نجت من التحطيم)" if sf >= 1.5 else "FAIL (خطر كسر عند الصدمة!)"

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), facecolor="#041022")
    for ax in (ax1, ax2):
        ax.set_facecolor("#061830")
        ax.tick_params(colors="#66d9ff")
        for sp in ax.spines.values(): sp.set_color("#00aaff")
        ax.grid(True, color="#0a2d52", linestyle="--", linewidth=0.6)
    ax1.plot(times, heights, color="#00f0ff", lw=2)
    ax1.set_title(f"Drop Height vs Time ({engine_used})", color="#00f0ff")
    ax1.set_xlabel("Time (s)", color="#9ec5ff"); ax1.set_ylabel("Height (m)", color="#9ec5ff")
    ax2.plot(times, forces_n, color="#ff4466", lw=2)
    ax2.set_title(f"Impact Spike: {peak_force_n} N ({peak_g}G)", color="#ff6b81")
    ax2.set_xlabel("Time (s)", color="#9ec5ff"); ax2.set_ylabel("Impact Force (N)", color="#9ec5ff")
    fig.tight_layout()
    plot_path = os.path.join(WORKSPACE, "crash_report.png")
    fig.savefig(plot_path, dpi=130, facecolor="#041022")
    plt.close(fig)

    report = {
        "file": os.path.basename(path),
        "engine": engine_used,
        "mass_kg": round(mass_kg, 4),
        "drop_height_m": drop_height_m,
        "impact_speed_mps": impact_speed_mps,
        "peak_impact_force_N": peak_force_n,
        "peak_deceleration_G": peak_g,
        "peak_impact_stress_MPa": peak_stress_mpa,
        "impact_safety_factor": sf,
        "verdict": verdict,
        "plot": "crash_report.png"
    }
    print(f"💥 [غرفة التحطيم - {engine_used}]: {report['file']} -> {verdict} (قوة {peak_force_n}N | SF={sf}x)")
    return json.dumps(report, ensure_ascii=False, indent=2)
