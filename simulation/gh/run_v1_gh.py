# -*- coding: utf-8 -*-
"""V1 check, Grasshopper side: solve Staff_Courtyard_Designer.gh (standard Ladybug components) for design
B_default of simulation/validation/designs_abc.json at 2 m spacing and save the per-point results.

Run in Rhino 8 (IronPython 2), e.g. headless:
  Rhino.exe /nosplash /runscript="_-RunPythonScript <project>\\simulation\\gh\\run_v1_gh.py _-Exit _No"
Set the environment variable STAFF_ROOT to the project folder (otherwise the folder above this file's folder).
Output: simulation/validation/gh_B_final.json  {x, y, day, h14, svf, sun}
"""
import os, traceback
ROOT = os.environ.get("STAFF_ROOT") or r"C:\Users\Hello\staff_v1"
LOG = os.path.join(ROOT, "simulation", "validation", "gh_B_final.log")
open(LOG, "a").write("boot\n")
SRC = r'''
import os, json, time
import System
import Rhino
import Grasshopper as GH
from Grasshopper.Kernel.Special import GH_NumberSlider, GH_ValueList, GH_BooleanToggle


GHF = os.path.join(ROOT, "simulation", "Staff_Courtyard_Designer.gh")
GHDIR = os.path.join(ROOT, "simulation", "gh")
OUT = os.path.join(ROOT, "simulation", "validation", "gh_B_final.json")
LOG = os.path.join(ROOT, "simulation", "validation", "gh_B_final.log")


def log(msg):
    with open(LOG, "a") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


log("start, root " + ROOT)
design = [d for d in json.load(open(os.path.join(ROOT, "simulation", "validation", "designs_abc.json")))
          if d["id"] == "B_default"][0]

Rhino.RhinoApp.GetPlugInObject("Grasshopper").LoadEditor()
io = GH.Kernel.GH_DocumentIO()
io.Open(GHF)
doc = io.Document
doc.FilePath = GHF
GH.Instances.DocumentServer.AddDocument(doc)
objs = dict((o.NickName, o) for o in doc.Objects)

# use the current code files in every script component
for nick, fn in (("Staff Designer", "staff_designer.py"), ("Staff Prep", "staff_prep.py"), ("Staff Summary", "staff_summary.py")):
    objs[nick].SetSource(open(os.path.join(GHDIR, fn)).read())

# design B_default, 2 m test points
objs["use_id"].Value = False
for n in ("parking_edge", "parking_shade", "tree_layout"):
    objs[n].SelectItem(int(design[n]))
for n in ("parking_pos", "tree_cover", "tree_radius", "grass_cover", "water_cover", "paving_albedo", "shade_cover"):
    objs[n].SetSliderValue(System.Decimal(float(design[n])))
objs["grid_step"].SetSliderValue(System.Decimal(2))
objs["run_utci"].Value = True
doc.Enabled = True
t0 = time.time()
doc.NewSolution(True)
log("solved in %.0f s" % (time.time() - t0))


def out(nick, name):
    c = objs[nick]
    p = [q for q in c.Params.Output if q.NickName == name][0]
    return [g.Value if not hasattr(g, "Value") or g.Value is not None else None for g in p.VolatileData.AllData(True)]


pts = out("Staff Designer", "points")
utci_comp = [o for o in doc.Objects if o.Name == "LB UTCI Comfort" or o.NickName == "LB UTCI Comfort"][0]
h2s = [o for o in doc.Objects if o.Name == "LB Human to Sky Relation" or o.NickName == "LB Human to Sky Relation"][0]


def odata(c, name):
    p = [q for q in c.Params.Output if q.NickName == name][0]
    res = []
    for g in p.VolatileData.AllData(True):
        v = g.Value if hasattr(g, "Value") else g
        res.append(v.Value if hasattr(v, "Value") and not hasattr(v, "values") else v)
    return res


utci = odata(utci_comp, "utci")
svf = [float(str(v)) for v in odata(h2s, "sky_exposure")]
fract = odata(objs["Staff Prep"], "fract_f")
hours = [d.hour for d in utci[0].datetimes]
i14 = hours.index(14)
res = {"x": [p.X for p in pts], "y": [p.Y for p in pts],
       "day": [sum(c.values) / len(c) for c in utci],
       "h14": [c.values[i14] for c in utci],
       "svf": svf,
       "sun": [sum(c.values) / len(c) for c in fract]}
json.dump(res, open(OUT, "w"))
log("wrote %d points, daytime mean %.4f" % (len(utci), sum(res["day"]) / len(utci)))

'''
try:
    import Rhino
    Rhino.RhinoApp.GetPlugInObject("Grasshopper").LoadEditor()
    exec(SRC, {"ROOT": ROOT, "__name__": "v1"})
except Exception:
    open(LOG, "a").write(traceback.format_exc())
