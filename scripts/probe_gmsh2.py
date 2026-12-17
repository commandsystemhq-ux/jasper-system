"""Verify the gmsh STL -> surface mesh path end-to-end on a real Titan asset."""
import gmsh
import numpy as np

gmsh.initialize()
gmsh.model.add("asset")
gmsh.model.mesh.importStl("/home/ubuntu/jasper/workspace/titan_gauntlet.stl", scale=1.0, binary=True)
gmsh.model.mesh.generate(2)
ntags, ncoords = gmsh.model.mesh.getNodes()
etags, ecoords = gmsh.model.mesh.getElements(2)
print("nodes:", len(ntags), "triangles:", len(etags[0]) // 3)
print("node coords shape:", np.asarray(ncoords).shape)
print("elem type tag:", etags[0], "(2=triangle)")
q = gmsh.model.mesh.getElementQualities()
print("quality keys:", list(q.keys())[:6])
gmsh.finalize()
print("GMESH STL PATH: OK")
