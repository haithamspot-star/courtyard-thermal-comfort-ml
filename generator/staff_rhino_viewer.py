# -*- coding: utf-8 -*-
"""Show the 1,200 Teaching Staff Housing courtyard designs in Rhino.

Run inside Rhino 8 (open StaffHousing.3dm first):
    _-RunPythonScript "F:\\Rhino\\generator\\staff_rhino_viewer.py"   (any drive letter works)
The command line then asks for a design id (0-1199). Options:
    Next / Previous   step through the designs one by one (Enter repeats Next)
    Grid              lay out a page of designs side by side (24 per page) east of the site, labelled
    Clear             remove everything the viewer drew
Everything is drawn on sub-layers of "10 Design viewer", so the existing site model is never touched.
"""
import csv
import os
import sys

import Rhino
import Rhino.Geometry as rg
import scriptcontext as sc
import System.Drawing as sd

try:                                    # files are found next to this script, so the project can move drives
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = r"F:\Rhino\generator"
sys.path.insert(0, HERE)
import staff_courtyard_gen as sg
reload(sg)

CSV = os.path.join(HERE, "design_samples_staff.csv")
PARENT = "10 Design viewer"
COL = {"apron": (207, 202, 192), "parking": (91, 91, 91), "water": (74, 163, 223),
       "grass": (140, 198, 109), "paving": (232, 220, 192)}
LAYERS = {"Ground": (232, 220, 192), "Trees": (46, 125, 50), "Canopies": (196, 138, 44),
          "Buildings": (190, 190, 190), "Labels": (0, 0, 0)}
GRID_COLS, PAGE = 6, 24
STEP = 210.0                     # m between designs in the grid
GRID_X0 = 330.0                  # m, first grid column starts east of the satellite photo
TREE_BASE = 3.0                  # m, crown base height (same as the simulation)

ROWS = list(csv.DictReader(open(CSV)))
SITE = sg.load_site()


def params(r):
    return dict((n, int(r[n]) if k == "cat" else float(r[n])) for n, lo, hi, k in sg.VARIABLES)


def layer(name):
    full = PARENT + "::" + name
    i = sc.doc.Layers.FindByFullPath(full, -1)
    if i >= 0:
        return i
    p = sc.doc.Layers.FindByFullPath(PARENT, -1)
    if p < 0:
        L = Rhino.DocObjects.Layer(); L.Name = PARENT
        p = sc.doc.Layers.Add(L)
    L = Rhino.DocObjects.Layer(); L.Name = name
    L.ParentLayerId = sc.doc.Layers[p].Id
    L.Color = sd.Color.FromArgb(*LAYERS[name])
    return sc.doc.Layers.Add(L)


RENDERED = Rhino.Display.DisplayModeDescription.FindByName("Rendered")


def attr(name, label=None):
    a = Rhino.DocObjects.ObjectAttributes()
    a.LayerIndex = layer(name)
    if name in ("Ground", "Canopies") and RENDERED:      # no mesh wires, true vertex colours in every viewport
        a.SetDisplayModeOverride(RENDERED)
    if label:
        a.Name = label
    return a


def clear():
    for name in LAYERS:
        i = sc.doc.Layers.FindByFullPath(PARENT + "::" + name, -1)
        if i >= 0:
            for o in sc.doc.Objects.FindByLayer(sc.doc.Layers[i]) or []:
                sc.doc.Objects.Delete(o, True)


def square_mesh(cells, z, colour=None):
    m = rg.Mesh()
    for c in cells:
        x, y = c[0], c[1]
        i = m.Vertices.Count
        for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
            m.Vertices.Add(x + dx, y + dy, z)
            if colour:
                m.VertexColors.Add(sd.Color.FromArgb(*colour(c)))
        m.Faces.AddFace(i, i + 1, i + 2, i + 3)
    m.Normals.ComputeNormals()
    m.Compact()
    return m


def draw(design_id, dx=0.0, dy=0.0, buildings=False):
    """Draw one design, moved by (dx, dy). Returns its metrics."""
    r = ROWS[int(design_id)]
    g = sg.generate(params(r), SITE)
    tag = "design %s" % r["id"]
    move = rg.Transform.Translation(dx, dy, 0)
    m = square_mesh(g["cells"], 0.05, lambda c: COL[c[2]])
    m.Transform(move)
    sc.doc.Objects.AddMesh(m, attr("Ground", tag))
    if g["canopies"]:
        cm = square_mesh(g["canopies"], sg.CANOPY_H)
        cm.Transform(move)
        sc.doc.Objects.AddMesh(cm, attr("Canopies", tag))
    trees = rg.Mesh()
    for x, y, rad in g["trees"]:
        trees.Append(rg.Mesh.CreateFromSphere(rg.Sphere(rg.Point3d(x + dx, y + dy, TREE_BASE + rad), rad), 10, 6))
        trees.Append(rg.Mesh.CreateFromCylinder(rg.Cylinder(rg.Circle(rg.Point3d(x + dx, y + dy, 0), 0.25), TREE_BASE), 1, 6))
    if trees.Vertices.Count:
        sc.doc.Objects.AddMesh(trees, attr("Trees", tag))
    if buildings:                    # copies of the fixed buildings next to each design in the grid
        for b in SITE["blocks"]:
            crv = rg.PolylineCurve([rg.Point3d(x + dx, y + dy, 0) for x, y in b + [b[0]]])
            if crv.ClosedCurveOrientation(rg.Vector3d.ZAxis) == rg.CurveOrientation.Clockwise:
                crv.Reverse()        # counter-clockwise outline -> the extrusion goes up, not down
            sc.doc.Objects.AddExtrusion(rg.Extrusion.Create(crv, g["height"], True), attr("Buildings", tag))
    k = g["metrics"]
    text = "#%s  %s parking, %s shade | trees %d%% (%s) | grass %d%% water %d%% | pergola %d%% | albedo %.2f" % (
        r["id"], sg.PARKING_EDGES[int(r["parking_edge"])], sg.PARKING_SHADES[int(r["parking_shade"])],
        round(100 * float(r["tree_cover"])), sg.TREE_LAYOUTS[int(r["tree_layout"])],
        round(100 * float(r["grass_cover"])), round(100 * float(r["water_cover"])),
        round(100 * float(r["shade_cover"])), float(r["paving_albedo"]))
    xs = [p[0] for p in SITE["outline"]]
    ys = [p[1] for p in SITE["outline"]]
    pl = rg.Plane.WorldXY
    pl.Origin = rg.Point3d(min(xs) + dx, max(ys) + dy + 4, 0)
    sc.doc.Objects.AddText(text, pl, 3.0 if buildings else 2.5, "Arial", False, False, attr("Labels", tag))
    return text


def grid(page):
    """Designs page*24 ... page*24+23 laid out 6 per row, east of the real site."""
    clear()
    first = page * PAGE
    for n, i in enumerate(range(first, min(first + PAGE, len(ROWS)))):
        draw(i, GRID_X0 + STEP * (n % GRID_COLS), -STEP * (n // GRID_COLS), buildings=True)
    return "page %d: designs %d-%d" % (page, first, min(first + PAGE, len(ROWS)) - 1)


def main():
    current = 0
    while True:
        gi = Rhino.Input.Custom.GetInteger()
        gi.SetCommandPrompt("Design id 0-%d (Enter = next)" % (len(ROWS) - 1))
        gi.SetDefaultInteger((current + 1) % len(ROWS))
        gi.SetLowerLimit(0, False)
        gi.SetUpperLimit(len(ROWS) - 1, False)
        gi.AcceptNothing(True)
        o_prev = gi.AddOption("Previous")
        o_grid = gi.AddOption("Grid")
        o_clear = gi.AddOption("Clear")
        res = gi.Get()
        if res == Rhino.Input.GetResult.Cancel:
            break
        if res == Rhino.Input.GetResult.Option:
            idx = gi.Option().Index
            if idx == o_prev:
                current = (current - 1) % len(ROWS)
            elif idx == o_grid:
                gp = Rhino.Input.Custom.GetInteger()
                gp.SetCommandPrompt("Grid page 0-%d (24 designs per page)" % ((len(ROWS) - 1) // PAGE))
                gp.SetDefaultInteger(current // PAGE)
                if gp.Get() == Rhino.Input.GetResult.Number:
                    print(grid(gp.Number()))
                    sc.doc.Views.Redraw()
                continue
            else:
                clear(); sc.doc.Views.Redraw()
                continue
        elif res == Rhino.Input.GetResult.Number:
            current = gi.Number()
        else:                                    # Enter
            current = (current + 1) % len(ROWS) if res == Rhino.Input.GetResult.Nothing else current
        clear()
        print(draw(current))
        sc.doc.Views.Redraw()


if __name__ == "__main__":
    main()
