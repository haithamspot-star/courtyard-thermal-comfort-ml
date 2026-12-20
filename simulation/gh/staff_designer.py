"""Staff Designer: one Teaching Staff Housing courtyard design from slider values (or from a design id).
Inputs:  root (str, project folder; leave empty = folder above this .gh file), use_id (bool), design_id (int 0-1199),
         parking_edge (0 south, 1 east, 2 south+east), parking_pos (0-1), parking_shade (0 trees, 1 canopy),
         tree_cover, tree_radius, tree_layout (0 even, 1 west faces, 2 open centres),
         grass_cover, water_cover, paving_albedo, shade_cover, grid_step (m, UTCI test-point spacing, default 2)
Outputs: ground (coloured mesh), trees (mesh), canopies (mesh), buildings (mesh), info (text), params (text),
         and for the Ladybug UTCI chain: points (test points, z=0), cells (heat-map squares), kinds, alb,
         context (buildings + tree crowns + canopies), epw (weather file path)
All physical parameters come from simulation/staff_physics.py (shared with the batch simulator).
"""
import csv, os, sys
import Rhino.Geometry as rg
import System.Drawing as sd
import scriptcontext

if not root:                         # empty root: the project folder is the parent of this .gh file's folder
    gh_path = ghenv.Component.OnPingDocument().FilePath
    root = os.path.dirname(os.path.dirname(gh_path)) if gh_path else r"F:\Rhino"
gen = os.path.join(root, "generator")
for f in (gen, os.path.join(root, "simulation")):
    if f not in sys.path:
        sys.path.insert(0, f)
import staff_courtyard_gen as sg
import staff_physics as ph
epw = os.path.join(root, "weather", ph.EPW_NAME)

COL = {"apron": (207, 202, 192), "parking": (91, 91, 91), "water": (74, 163, 223),
       "grass": (140, 198, 109), "paving": (232, 220, 192)}

# the site and its 1 m grid are cached between runs (the slow part); both are rebuilt when the generator or the
# site geometry file changes on disk
key = "staff_site"
stamp = (os.path.getmtime(sg.__file__.replace(".pyc", ".py")), os.path.getmtime(sg.SITE_JSON),
         os.path.getmtime(ph.__file__.replace(".pyc", ".py")))
if scriptcontext.sticky.get(key + "_stamp") != stamp:
    reload(sg)
    reload(ph)
    scriptcontext.sticky.pop(key, None)
    scriptcontext.sticky[key + "_stamp"] = stamp
if key not in scriptcontext.sticky:
    scriptcontext.sticky[key] = sg.load_site()
site = scriptcontext.sticky[key]

if use_id:
    rows = list(csv.DictReader(open(os.path.join(gen, "design_samples_staff.csv"))))
    r = rows[int(design_id)]
    p = dict((n, int(r[n]) if k == "cat" else float(r[n])) for n, lo, hi, k in sg.VARIABLES)
    label = "design #%d (from design_samples_staff.csv)" % int(design_id)
else:
    p = {"parking_edge": int(float(parking_edge)), "parking_pos": float(parking_pos),
         "parking_shade": int(float(parking_shade)), "tree_cover": float(tree_cover),
         "tree_radius": float(tree_radius), "tree_layout": int(float(tree_layout)),
         "grass_cover": float(grass_cover), "water_cover": float(water_cover),
         "paving_albedo": float(paving_albedo), "shade_cover": float(shade_cover)}
    label = "custom design (sliders)"
g = sg.generate(p, site)


def squares(cells, z, colour):
    m = rg.Mesh()
    for c in cells:
        i = m.Vertices.Count
        for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
            m.Vertices.Add(c[0] + dx, c[1] + dy, z)
            m.VertexColors.Add(sd.Color.FromArgb(*colour(c)))
        m.Faces.AddFace(i, i + 1, i + 2, i + 3)
    m.Normals.ComputeNormals()
    return m


def paint(m, rgb):
    m.VertexColors.CreateMonotoneMesh(sd.Color.FromArgb(*rgb))
    return m


ground = squares(g["cells"], 0.05, lambda c: COL[c[2]])
canopies = squares(g["canopies"], sg.CANOPY_H, lambda c: (196, 138, 44) if c[2] == "pergola" else (122, 79, 176))
trees = rg.Mesh()
for x, y, rad in g["trees"]:
    trees.Append(rg.Mesh.CreateFromSphere(rg.Sphere(rg.Point3d(x, y, 3.0 + rad), rad), 10, 6))
    trees.Append(rg.Mesh.CreateFromCylinder(rg.Cylinder(rg.Circle(rg.Point3d(x, y, 0), 0.25), 3.0), 1, 6))
paint(trees, (46, 125, 50))
buildings = rg.Mesh()
import json
for b in json.load(open(sg.SITE_JSON))["buildings"].values():   # real heights: towers 38.4 m, mosque 8 / 4 m
    crv = rg.PolylineCurve([rg.Point3d(x, y, 0) for x, y in b["pts"] + [b["pts"][0]]])
    if crv.ClosedCurveOrientation(rg.Vector3d.ZAxis) == rg.CurveOrientation.Clockwise:
        crv.Reverse()                    # counter-clockwise outline -> the extrusion goes up, not down
    for face in rg.Mesh.CreateFromBrep(rg.Extrusion.Create(crv, b["height_m"], True).ToBrep(),
                                       rg.MeshingParameters.Default):    # one mesh per brep face: keep them all
        buildings.Append(face)
paint(buildings, (190, 190, 190))

# ---- UTCI test points: every grid_step-th 1 m cell (2 m -> about 3,000 points, ~2-3 min per run)
step = int(grid_step) if grid_step else 2
pts = [c for c in g["cells"] if int(c[0]) % step == 0 and int(c[1]) % step == 0]
points = [rg.Point3d(x, y, 0) for x, y, k in pts]
kinds = [ph.thermal_kind(k) for x, y, k in pts]             # grass / water / hard ground
alb = [ph.cell_albedo(k, p["paving_albedo"]) for x, y, k in pts]
cells = rg.Mesh()
for x, y, k in pts:
    i = cells.Vertices.Count
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        cells.Vertices.Add(x + dx * step / 2.0, y + dy * step / 2.0, 0.1)
    cells.Faces.AddFace(i, i + 1, i + 2, i + 3)
cells.Normals.ComputeNormals()


# ---- obstacle meshes for the sun/sky ray test: exact same shapes and areas, buildings and canopies built from
#      a few large faces instead of thousands of small ones (much faster ray tests, identical shading)
def strips(cell_list, z):
    """Merge 1 m canopy cells that touch along X into one quad per run."""
    rows = {}
    for c in cell_list:
        rows.setdefault(round(c[1], 1), []).append(c[0])
    m = rg.Mesh()
    for y, xs in rows.items():
        xs.sort()
        start = prev = xs[0]
        for x in xs[1:] + [None]:
            if x is not None and abs(x - prev - 1.0) < 1e-6:
                prev = x
                continue
            i = m.Vertices.Count
            for vx, vy in ((start - .5, y - .5), (prev + .5, y - .5), (prev + .5, y + .5), (start - .5, y + .5)):
                m.Vertices.Add(vx, vy, z)
            m.Faces.AddFace(i, i + 1, i + 2, i + 3)
            if x is not None:
                start = prev = x
    return m


def box_walls(pts2d, h):
    """Walls (one quad per edge) + roof of an extruded outline."""
    m = rg.Mesh()
    n = len(pts2d)
    for k in range(n):
        (x0, y0), (x1, y1) = pts2d[k], pts2d[(k + 1) % n]
        i = m.Vertices.Count
        for vx, vy, vz in ((x0, y0, 0), (x1, y1, 0), (x1, y1, h), (x0, y0, h)):
            m.Vertices.Add(vx, vy, vz)
        m.Faces.AddFace(i, i + 1, i + 2, i + 3)
    roof = rg.Mesh.CreateFromClosedPolyline(rg.Polyline([rg.Point3d(x, y, h) for x, y in pts2d + [pts2d[0]]]))
    if roof:
        m.Append(roof)
    return m


ctx_bld = rg.Mesh()
for b in json.load(open(sg.SITE_JSON))["buildings"].values():
    ctx_bld.Append(box_walls([tuple(q) for q in b["pts"]], b["height_m"]))
ctx_trees = rg.Mesh()                             # crowns for the ray test: fine facets, silhouette of a true sphere
for x, y, rad in g["trees"]:
    ctx_trees.Append(rg.Mesh.CreateFromSphere(rg.Sphere(rg.Point3d(x, y, ph.TREE_BASE + rad),
                                                        rad * ph.CROWN_MESH_SCALE), ph.CROWN_MESH[0], ph.CROWN_MESH[1]))
    if ph.TRUNKS_IN_RAY_TEST:
        ctx_trees.Append(rg.Mesh.CreateFromCylinder(rg.Cylinder(rg.Circle(rg.Point3d(x, y, 0), ph.TRUNK_RADIUS),
                                                                ph.TREE_BASE), 1, 6))
ctx_can = strips(g["canopies"], sg.CANOPY_H)      # same canopy area, merged into strips
context = [m_ for m_ in (ctx_bld, ctx_trees, ctx_can) if m_.Vertices.Count]
print("context faces: buildings %d, trees %d, canopies %d" % (ctx_bld.Faces.Count, ctx_trees.Faces.Count,
                                                            ctx_can.Faces.Count))

m = g["metrics"]
info = "\n".join([
    label,
    "parking: %d bays (%s, need %d) - %s" % (m["n_bays"], "OK" if m["parking_ok"] else "NOT ENOUGH", sg.N_PARKING_REQ,
                                             sg.PARKING_SHADES[p["parking_shade"]] + " shade"),
    "trees: %d (crowns %.0f m2)" % (m["n_trees"], m["tree_canopy_m2"]),
    "grass %.0f m2 | water %.0f m2 | paving %.0f m2" % (m["grass_m2"], m["water_m2"], m["paving_m2"]),
    "pergolas + parking canopies: %.0f m2" % m["canopy_m2"],
    "open ground %.0f m2 | site coverage %.0f %%" % (m["open_m2"], 100 * m["site_coverage"]),
    "UTCI test points: %d (every %d m)" % (len(points), step),
])
params = "\n".join("%s = %s" % (k, p[k]) for k, lo, hi, kd in sg.VARIABLES)
print(info)
