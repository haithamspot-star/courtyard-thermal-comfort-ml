# -*- coding: utf-8 -*-
"""Build simulation/Staff_Courtyard_Designer.gh (run inside Rhino 8 with Grasshopper and Ladybug Tools 1.10 loaded).

Left half:  sliders / value lists for every design variable -> IronPython 2 Script 'Staff Designer' (staff_designer.py)
            -> coloured preview meshes + summary panels. A toggle switches to browsing the 1,200 sampled designs.
Right half: the Ladybug UTCI chain (same method as GV_UTCI_check.gh, validated against the headless simulation):
            Import EPW -> 15 July 08-18 h -> Human to Sky -> Staff Prep -> Outdoor Solar MRT -> UTCI -> Summary
            -> Spatial Heatmap. It only runs while the 'run_utci' toggle is True (a run takes a few minutes).
All paths are relative to the .gh file, so the project folder can sit on any drive.
Run in Rhino:  execfile(r"<project>\\simulation\\gh\\build_staff_designer.py")
"""
import os
import sys
import System
import System.Drawing as sd
import Grasshopper as GH
from Grasshopper.Kernel import GH_ParameterSide, GH_ParamAccess
from Grasshopper.Kernel.Special import GH_NumberSlider, GH_ValueList, GH_ValueListItem, GH_BooleanToggle, GH_Panel, GH_Group

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder, any drive
GHDIR = os.path.join(ROOT, "simulation", "gh")
sys.path.insert(0, os.path.join(ROOT, "simulation"))
import staff_physics as ph             # shared physical parameters
reload(ph)
OUT = os.path.join(ROOT, "simulation", "Staff_Courtyard_Designer.gh")

doc = GH.Kernel.GH_Document()
GH.Instances.DocumentServer.AddDocument(doc)
GH.Instances.ActiveCanvas.Document = doc
doc.Enabled = False                  # no solving while the definition is being built
PROXY = dict((p.Desc.Name, p) for p in GH.Instances.ComponentServer.ObjectProxies)


def at(obj, x, y):
    obj.CreateAttributes()
    obj.Attributes.Pivot = sd.PointF(x, y)
    doc.AddObject(obj, False)
    return obj


def lb(name, x, y):
    return at(PROXY[name].CreateInstance(), x, y)


def ins(c):
    return dict((p.NickName, p) for p in c.Params.Input)


def outs(c):
    return dict((p.NickName, p) for p in c.Params.Output)


def script(name, code_file, inputs, outputs, x, y, lists=()):
    """Rhino 8 'IronPython 2 Script' component (the current script component; the GhPython one is marked OLD).
    IronPython 2 because the Ladybug Tools Grasshopper libraries run in IronPython."""
    c = PROXY["IronPython 2 Script"].CreateInstance()
    c.CreateAttributes()
    c.NickName = name
    for p in list(c.Params.Input):
        c.Params.UnregisterInputParameter(p)
    for p in [q for q in c.Params.Output if q.NickName != "out"]:   # keep the built-in 'out' (print) output
        c.Params.UnregisterOutputParameter(p)
    for i, n in enumerate(inputs):
        prm = c.CreateParameter(GH_ParameterSide.Input, i)
        prm.NickName = prm.Name = n
        if n in lists:
            prm.Access = GH_ParamAccess.list
        c.Params.RegisterInputParam(prm)
    for i, n in enumerate(outputs):
        prm = c.CreateParameter(GH_ParameterSide.Output, i + 1)
        prm.NickName = prm.Name = n
        c.Params.RegisterOutputParam(prm)
    c.VariableParameterMaintenance()
    c.Params.OnParametersChanged()
    c.SetSource(open(os.path.join(GHDIR, code_file)).read())
    c.Attributes.Pivot = sd.PointF(x, y)
    doc.AddObject(c, False)
    return c


def setv(param, value):
    param.PersistentData.Clear()
    param.SetPersistentData(value)


def slider(name, lo, hi, val, dec, x, y, width=300):
    s = GH_NumberSlider()
    s.CreateAttributes()
    s.NickName = name
    s.Slider.Minimum = System.Decimal(lo)
    s.Slider.Maximum = System.Decimal(hi)
    s.Slider.DecimalPlaces = dec
    s.Slider.Type = GH.GUI.Base.GH_SliderAccuracy.Integer if dec == 0 else GH.GUI.Base.GH_SliderAccuracy.Float
    s.SetSliderValue(System.Decimal(val))
    s.Attributes.Pivot = sd.PointF(x, y)
    s.Attributes.Bounds = sd.RectangleF(x, y, width, 20)
    doc.AddObject(s, False)
    return s


def vlist(name, items, x, y):
    v = GH_ValueList()
    v.CreateAttributes()
    v.NickName = name
    v.ListItems.Clear()
    for label, expr in items:
        v.ListItems.Add(GH_ValueListItem(label, expr))
    v.Attributes.Pivot = sd.PointF(x, y)
    doc.AddObject(v, False)
    return v


def toggle(name, value, x, y):
    t = GH_BooleanToggle()
    t.CreateAttributes()
    t.NickName = name
    t.Value = value
    t.Attributes.Pivot = sd.PointF(x, y)
    doc.AddObject(t, False)
    return t


def panel(name, x, y, w, h, text=None):
    p = GH_Panel()
    p.CreateAttributes()
    p.NickName = name
    if text is not None:
        p.UserText = text
    p.Attributes.Pivot = sd.PointF(x, y)
    p.Attributes.Bounds = sd.RectangleF(x, y, w, h)
    doc.AddObject(p, False)
    return p


def group(name, objs, rgb):
    gr = GH_Group()
    gr.CreateAttributes()
    gr.NickName = name
    gr.Colour = sd.Color.FromArgb(150, *rgb)
    for o in objs:
        gr.AddObject(o.InstanceGuid)
    doc.AddObject(gr, False)


# ================================================================ designer (left half)
X = 80
use_id = toggle("use_id", False, X, 90)
did = slider("design_id", 0, 1199, 0, 0, X, 120)
lists = {
    "parking_edge": vlist("parking_edge", [("south", "0"), ("east", "1"), ("south + east", "2")], X, 200),
    "parking_shade": vlist("parking_shade", [("shade trees", "0"), ("canopy (PV / pergola)", "1")], X, 270),
    "tree_layout": vlist("tree_layout", [("even", "0"), ("west faces", "1"), ("open centres", "2")], X, 340),
}
lists["parking_edge"].SelectItem(2)
lists["tree_layout"].SelectItem(1)
SPEC = [("parking_pos", 0, 1, 0.5, 2), ("tree_cover", 0, 0.5, 0.3, 2), ("tree_radius", 2, 5, 3.5, 1),
        ("grass_cover", 0, 0.6, 0.3, 2), ("water_cover", 0, 0.1, 0.03, 2), ("paving_albedo", 0.1, 0.7, 0.45, 2),
        ("shade_cover", 0, 0.3, 0.15, 2)]
sl = dict((n, slider(n, lo, hi, v, d, X, 420 + 30 * k)) for k, (n, lo, hi, v, d) in enumerate(SPEC))
grid = slider("grid_step", 1, 4, 2, 0, 1500, -70, 220)     # sits in group 5, next to run_utci

DES_IN = ["root", "use_id", "design_id", "parking_edge", "parking_pos", "parking_shade", "tree_cover",
          "tree_radius", "tree_layout", "grass_cover", "water_cover", "paving_albedo", "shade_cover", "grid_step"]
DES_OUT = ["ground", "trees", "canopies", "buildings", "info", "params",
           "points", "cells", "kinds", "alb", "context", "epw"]
des = script("Staff Designer", "staff_designer.py", DES_IN, DES_OUT, 700, 260)
I = ins(des)
I["use_id"].AddSource(use_id)
I["design_id"].AddSource(did)
I["grid_step"].AddSource(grid)
for n, o in list(lists.items()) + list(sl.items()):
    I[n].AddSource(o)
D = outs(des)

info = panel("Design summary", 1000, 150, 380, 150)
info.AddSource(D["info"])
vals = panel("Variable values", 1000, 320, 260, 180)
vals.AddSource(D["params"])

group("1  Browse the 1,200 designs: set use_id = True, drag design_id", [use_id, did], (180, 210, 255))
group("2  Design your own (use_id = False): parking, trees, ground, shade",
      list(lists.values()) + list(sl.values()), (190, 235, 190))
group("3  Generator - right-click an output > Bake to keep the result", [des], (230, 200, 255))
group("4  Design results", [info, vals], (255, 210, 190))

# ================================================================ Ladybug UTCI chain (right half)
U = 1500
run = toggle("run_utci", False, U, -200)
step_note = panel("UTCI note", U + 260, -200, 420, 70,
                  "Set run_utci = True to simulate this design (15 July, 08-18 h).\n"
                  "grid_step 2 m: about 10 min per run (more trees = longer). Turn it off while you move sliders.")
group("5  Run the comfort simulation", [run, grid, step_note], (255, 120, 120))

epw = lb("LB Import EPW", U, 180)
ins(epw)["_epw_file"].AddSource(D["epw"])
E = outs(epw)
per = lb("LB Analysis Period", U, 420)
for n, v in (("_start_month_", ph.MONTH), ("_start_day_", ph.DAY), ("_start_hour_", ph.HOURS[0]),
             ("_end_month_", ph.MONTH), ("_end_day_", ph.DAY), ("_end_hour_", ph.HOURS[-1])):
    setv(ins(per)[n], GH.Kernel.Types.GH_Integer(v))
group("6  Weather: Alexandria EPW, 15 July 08-18 h", [epw, per], (180, 210, 255))

h2s = lb("LB Human to Sky Relation", U + 380, 180)
H = ins(h2s)
H["_location"].AddSource(E["location"])
H["_position"].AddSource(D["points"])
H["_context"].AddSource(D["context"])
setv(H["_pt_count_"], GH.Kernel.Types.GH_Integer(1))
setv(H["_height_"], GH.Kernel.Types.GH_Number(ph.HUMAN_HEIGHT))   # standing adult (Ladybug / ASHRAE 55 SolarCal default)
H["_run"].AddSource(run)
HO = outs(h2s)
group("7  Sun and sky seen from each point (buildings, trees, canopies)", [h2s], (255, 190, 230))

prep = script("Staff Prep", "staff_prep.py",
              ["root", "location", "period", "dbt", "rh", "ws", "dnr", "dhr", "hir",
               "fract", "svf", "kinds", "alb"],
              ["ta_f", "rh_f", "wind_f", "dnr_f", "dhr_f", "hir_f", "fract_f", "srf_t"],
              U + 760, 180, lists=("fract", "svf", "kinds", "alb"))
P = ins(prep)
for n, src in (("location", E["location"]), ("period", outs(per)["period"]), ("dbt", E["dry_bulb_temperature"]),
               ("rh", E["relative_humidity"]), ("ws", E["wind_speed"]), ("dnr", E["direct_normal_rad"]),
               ("dhr", E["diffuse_horizontal_rad"]), ("hir", E["horizontal_infrared_rad"]),
               ("fract", HO["fract_body_exp"]), ("svf", HO["sky_exposure"]), ("kinds", D["kinds"]),
               ("alb", D["alb"])):
    P[n].AddSource(src)
PO = outs(prep)

mrt = lb("LB Outdoor Solar MRT", U + 1140, 180)
M = ins(mrt)
for n, src in (("_location", E["location"]), ("_surface_temp", PO["srf_t"]), ("_dir_norm_rad", PO["dnr_f"]),
               ("_diff_horiz_rad", PO["dhr_f"]), ("_horiz_infrared", PO["hir_f"]), ("fract_body_exp_", PO["fract_f"]),
               ("sky_exposure_", HO["sky_exposure"]), ("_ground_ref_", D["alb"])):
    M[n].AddSource(src)
M["_run"].AddSource(run)

utci = lb("LB UTCI Comfort", U + 1520, 180)
C = ins(utci)
for n, src in (("_air_temp", PO["ta_f"]), ("_mrt_", outs(mrt)["mrt"]), ("_rel_humid", PO["rh_f"]),
               ("_wind_vel_", PO["wind_f"])):
    C[n].AddSource(src)
C["_run"].AddSource(run)
group("8  Surface temps, wind, MRT and UTCI", [prep, mrt, utci], (190, 235, 190))

summ = script("Staff Summary", "staff_summary.py", ["utci", "fract", "svf"],
              ["result", "utci_day_mean", "utci_14_mean", "svf_mean", "sun_frac_day", "point_day_mean"],
              U + 1900, 180, lists=("utci", "fract", "svf"))
S = ins(summ)
S["utci"].AddSource(outs(utci)["utci"])
S["fract"].AddSource(PO["fract_f"])
S["svf"].AddSource(HO["sky_exposure"])
res = panel("UTCI result", U + 1900, 420, 420, 60)
res.AddSource(outs(summ)["result"])

leg = lb("LB Legend Parameters", U + 2280, 420)
setv(ins(leg)["min_"], GH.Kernel.Types.GH_Number(32))
setv(ins(leg)["max_"], GH.Kernel.Types.GH_Number(40))
setv(ins(leg)["seg_count_"], GH.Kernel.Types.GH_Integer(9))
hm = lb("LB Spatial Heatmap", U + 2280, 180)
HM = ins(hm)
HM["_values"].AddSource(outs(summ)["point_day_mean"])
HM["_mesh"].AddSource(D["cells"])
HM["legend_par_"].AddSource(outs(leg)["leg_par"])
setv(HM["legend_title_"], GH.Kernel.Types.GH_String("Daytime UTCI (C)"))
group("9  Results and heat map", [summ, res, leg, hm], (255, 210, 190))

doc.Enabled = True
doc.FilePath = OUT
doc.NewSolution(False)
GH.Kernel.GH_DocumentIO(doc).SaveQuiet(OUT)
print(OUT, des.RuntimeMessageLevel)
