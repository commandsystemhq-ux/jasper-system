"""Probe the real gmsh Python API surface for STL meshing (no guessing)."""
import gmsh

gmsh.initialize()
print("model attrs:", [a for a in dir(gmsh.model) if not a.startswith("_")])
print("occ attrs:", [a for a in dir(gmsh.model.occ) if not a.startswith("_")])
print("mesh attrs:", [a for a in dir(gmsh.model.mesh) if not a.startswith("_")])

# Attempt the STL surface-meshing path
gmsh.model.add("probe")
gmsh.option.setNumber("Mesh.SurfaceAlgorithm", 2)
gmsh.option.setNumber("Mesh.SizeMax", 0.05)
try:
    # documented path for surface meshes (STL): import via occ? or direct?
    gmsh.model.occ.importBrep("/home/ubuntu/jasper/workspace/titan_gauntlet.stl")
    print("importBrep: OK (unexpected for STL)")
except Exception as e:
    print("importBrep failed:", type(e).__name__, str(e)[:120])
gmsh.finalize()
