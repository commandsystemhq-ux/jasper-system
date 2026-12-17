#!/usr/bin/env python
"""JASPER Parametric Planetary Gearbox Assembly — CadQuery build.

Generates a high-detail, multi-part mechanical assembly:
  1. Base plate (filleted corners, counterbored mounting holes, central boss)
  2. Housing (cylindrical shell, top flange, 6 radial ribs)
  3. Sun gear (12T) with input shaft + keyway
  4. 3x planet gears (18T) on carrier pins
  5. Ring gear (48T internal teeth)
  6. 8x hex bolts (4 flange + 4 base)

Exports ONE combined multi-part STL into /home/ubuntu/jasper/workspace/
so the 3D Workspace loads it live, plus params + metrics JSON.
"""
import json
import math
import os
import time

import cadquery as cq

WORKSPACE = "/home/ubuntu/jasper/workspace"
OUT_STL = os.path.join(WORKSPACE, "jasper_planetary_gearbox.stl")
OUT_PARAMS = os.path.join(WORKSPACE, "jasper_planetary_gearbox_params.json")
OUT_METRICS = os.path.join(WORKSPACE, "jasper_planetary_gearbox_metrics.json")

# ---------------- Parametric definition ----------------
P = {
    "module": 2.0,
    "sun_teeth": 12,
    "planet_teeth": 18,
    "ring_teeth": 48,
    "gear_height": 44.0,
    "base_size": 150.0,
    "base_thickness": 8.0,
    "boss_radius": 66.0,
    "boss_height": 6.0,
    "housing_outer_r": 64.0,
    "housing_inner_r": 58.0,
    "housing_height": 44.0,
    "flange_outer_r": 72.0,
    "flange_height": 6.0,
    "rib_count": 6,
    "rib_thickness": 5.0,
    "rib_outer_r": 68.0,
    "shaft_radius": 5.0,
    "shaft_length": 60.0,
    "planet_pin_radius": 4.0,
    "sun_bore": 5.5,
    "planet_bore": 4.5,
}

M = P["module"]
SUN_N, PLANET_N, RING_N = P["sun_teeth"], P["planet_teeth"], P["ring_teeth"]
sun_pitch = M * SUN_N / 2            # 12
planet_pitch = M * PLANET_N / 2      # 18
ring_pitch = M * RING_N / 2          # 48
CENTER = sun_pitch + planet_pitch    # 30 (planet carrier radius)

sun_tip = sun_pitch + M              # 13
sun_root = sun_pitch - 1.25 * M      # 9.5
planet_tip = planet_pitch + M        # 19
planet_root = planet_pitch - 1.25 * M  # 15.5
ring_tip = ring_pitch - M            # 46 (innermost, internal teeth)
ring_root = ring_pitch + 1.25 * M    # 50.5

Z0 = P["base_thickness"] + P["boss_height"]  # 14 -> housing/gear base plane
GH = P["gear_height"]

t0 = time.time()
print(f"[gearbox] mesh check: sun_tip={sun_tip} planet_root={planet_root} "
      f"planet_tip={planet_tip} ring_tip={ring_tip} ring_root={ring_root}")
assert planet_tip + CENTER < ring_root, "planet tips must clear ring root"
assert planet_root + CENTER < ring_tip, "planet roots must clear ring tips"
assert sun_tip < planet_root, "sun tips must clear planet roots"


def gear_solid(teeth, root_r, tip_r, height, bore=None):
    """Trapezoidal-tooth gear (works for external AND internal teeth)."""
    step = 2 * math.pi / teeth
    pts = []
    for i in range(teeth):
        a = i * step
        for r, f in ((root_r, 0.0), (tip_r, 0.25), (tip_r, 0.5), (root_r, 0.75)):
            pts.append((r * math.cos(a + f * step), r * math.sin(a + f * step)))
    wp = cq.Workplane("XY").polyline(pts).close().extrude(height)
    if bore:
        wp = wp.faces(">Z").workplane().hole(bore)
    return wp


def chamfer_safe(wp, size, selector):
    try:
        return wp.edges(selector).chamfer(size)
    except Exception as e:
        print(f"[gearbox] chamfer skipped ({e})")
        return wp


def fillet_safe(wp, size, selector):
    try:
        return wp.edges(selector).fillet(size)
    except Exception as e:
        print(f"[gearbox] fillet skipped ({e})")
        return wp


parts = {}

# ---------------- 1) Base plate + boss ----------------
print("[gearbox] building base plate...")
base = cq.Workplane("XY").box(
    P["base_size"], P["base_size"], P["base_thickness"], centered=(True, True, False)
)
base = fillet_safe(base, 10.0, "|Z")  # vertical corner edges
for (x, y) in [(60, 60), (60, -60), (-60, 60), (-60, -60)]:
    base = base.faces(">Z").workplane().center(x, y).circle(3.5).cutBlind(P["base_thickness"])
    base = base.faces(">Z").workplane().center(x, y).circle(6.0).cutBlind(4.0)
boss = (
    cq.Workplane("XY")
    .circle(P["boss_radius"]).extrude(P["boss_height"])
    .translate((0, 0, P["base_thickness"]))
)
base = base.union(boss)
parts["base_plate"] = base

# ---------------- 2) Housing + flange + ribs ----------------
print("[gearbox] building housing...")
housing = (
    cq.Workplane("XY")
    .circle(P["housing_outer_r"]).extrude(P["housing_height"])
    .translate((0, 0, Z0))
)
housing = housing.faces(">Z").workplane().circle(P["housing_inner_r"]).cutBlind(P["housing_height"])

flange = (
    cq.Workplane("XY")
    .circle(P["flange_outer_r"]).extrude(P["flange_height"])
    .translate((0, 0, Z0 + P["housing_height"]))
)
flange = flange.faces(">Z").workplane().circle(P["housing_inner_r"]).cutBlind(P["flange_height"])
for ang in (45, 135, 225, 315):
    x = 65 * math.cos(math.radians(ang))
    y = 65 * math.sin(math.radians(ang))
    flange = flange.faces(">Z").workplane().center(x, y).circle(3.4).cutBlind(P["flange_height"])
housing = housing.union(flange)

# 6 radial ribs — XZ workplane normal is -Y, so extrude(t).translate((0, t/2, 0))
# centers the rib at y=0 (verified lesson from deep memory).
t = P["rib_thickness"]
ribs = None
for k in range(P["rib_count"]):
    rib = (
        cq.Workplane("XZ")
        .center((P["housing_inner_r"] + P["rib_outer_r"]) / 2, Z0 + P["housing_height"] / 2)
        .rect(P["rib_outer_r"] - P["housing_inner_r"], P["housing_height"])
        .extrude(t)
        .translate((0, t / 2, 0))
        .rotate((0, 0, 1), (0, 0, 0), 360.0 * k / P["rib_count"])
    )
    ribs = rib if ribs is None else ribs.union(rib)
housing = housing.union(ribs)
housing = chamfer_safe(housing, 1.0, ">Z")
parts["housing"] = housing

# ---------------- 3) Sun gear + shaft ----------------
print("[gearbox] building sun gear + shaft...")
sun = gear_solid(SUN_N, sun_root, sun_tip, GH, bore=P["sun_bore"])
sun = sun.rotate((0, 0, 1), (0, 0, 0), -26.25)  # root centered at +X for meshing
sun = sun.translate((0, 0, Z0))
parts["sun_gear"] = sun

shaft = (
    cq.Workplane("XY")
    .circle(P["shaft_radius"]).extrude(P["shaft_length"])
    .translate((0, 0, Z0 - 2))
)
key = (
    cq.Workplane("XY")
    .box(3.0, 2.0, 14.0, centered=(True, True, False))
    .translate((0, 0, Z0 + GH - 16))
)
shaft = shaft.cut(key)
shaft = chamfer_safe(shaft, 0.8, ">Z")
parts["input_shaft"] = shaft

# ---------------- 4) Planets + carrier pins ----------------
print("[gearbox] building planets...")
for k in range(3):
    ang = 90 + 120 * k
    px = CENTER * math.cos(math.radians(ang))
    py = CENTER * math.sin(math.radians(ang))
    planet = gear_solid(PLANET_N, planet_root, planet_tip, GH, bore=P["planet_bore"])
    planet = planet.rotate((0, 0, 1), (0, 0, 0), 12.5)  # meshing offset
    planet = planet.translate((px, py, Z0))
    parts[f"planet_{k + 1}"] = planet
    pin = (
        cq.Workplane("XY")
        .circle(P["planet_pin_radius"]).extrude(GH)
        .translate((px, py, Z0))
    )
    parts[f"carrier_pin_{k + 1}"] = pin

# ---------------- 5) Ring gear (internal teeth) ----------------
print("[gearbox] building ring gear...")
ring = (
    cq.Workplane("XY")
    .circle(58.0).extrude(GH)
    .translate((0, 0, Z0))
    .union(gear_solid(RING_N, ring_root, ring_tip, GH).translate((0, 0, Z0)))
)
ring = ring.faces(">Z").workplane().circle(ring_tip).cutBlind(GH)
parts["ring_gear"] = ring

# ---------------- 6) Hex bolts ----------------
print("[gearbox] building bolts...")


def hex_bolt(head_r, head_h, shank_r, shank_l, x, y, z_base):
    shank = cq.Workplane("XY").circle(shank_r).extrude(shank_l).translate((x, y, z_base))
    head = cq.Workplane("XY").polygon(6, head_r).extrude(head_h).translate((x, y, z_base + shank_l))
    return shank.union(head)


for i, ang in enumerate((45, 135, 225, 315)):
    x = 65 * math.cos(math.radians(ang))
    y = 65 * math.sin(math.radians(ang))
    parts[f"flange_bolt_{i + 1}"] = hex_bolt(5.5, 5.0, 3.0, 10.0, x, y, Z0 + P["housing_height"] - 4)
for i, (x, y) in enumerate([(60, 60), (60, -60), (-60, 60), (-60, -60)]):
    parts[f"base_bolt_{i + 1}"] = hex_bolt(4.5, 4.0, 2.5, 12.0, x, y, 0.0)

# ---------------- Export combined multi-part STL ----------------
print(f"[gearbox] {len(parts)} parts: {sorted(parts.keys())}")
assembly = cq.Compound.makeCompound([wp.val() for wp in parts.values()])
cq.exporters.export(assembly, OUT_STL, exportType="STL", tolerance=0.05)
size = os.path.getsize(OUT_STL)
print(f"[gearbox] STL written: {OUT_STL} ({size/1024:.1f} KB)")

# ---------------- Verify with trimesh ----------------
import trimesh

mesh = trimesh.load(OUT_STL)
if isinstance(mesh, trimesh.Scene):
    bodies = list(mesh.geometry.values())
else:
    bodies = [mesh]
bodies = [b for b in bodies if len(getattr(b, "faces", [])) > 0]
metrics = {
    "file": OUT_STL,
    "size_bytes": size,
    "body_count": len(bodies),
    "total_vertices": int(sum(len(b.vertices) for b in bodies)),
    "total_faces": int(sum(len(b.faces) for b in bodies)),
    "watertight_bodies": sum(1 for b in bodies if b.is_watertight),
    "bounding_box": [round(float(v), 3) for v in mesh.extents],
    "volume_mm3": round(float(sum(b.volume for b in bodies if b.is_watertight)), 1),
    "build_seconds": round(time.time() - t0, 2),
    "parts": sorted(parts.keys()),
}
with open(OUT_METRICS, "w") as f:
    json.dump(metrics, f, indent=2)
with open(OUT_PARAMS, "w") as f:
    json.dump(
        {
            **P,
            "sun_pitch_r": sun_pitch, "sun_tip_r": sun_tip, "sun_root_r": sun_root,
            "planet_pitch_r": planet_pitch, "planet_tip_r": planet_tip, "planet_root_r": planet_root,
            "ring_pitch_r": ring_pitch, "ring_tip_r": ring_tip, "ring_root_r": ring_root,
            "carrier_radius": CENTER, "gear_base_z": Z0,
        },
        f, indent=2,
    )
print("[gearbox] METRICS:", json.dumps(metrics, indent=2))
print("[gearbox] DONE in", round(time.time() - t0, 1), "s")
