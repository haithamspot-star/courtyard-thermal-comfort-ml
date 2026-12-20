# -*- coding: utf-8 -*-
"""Settings and helpers shared by the headless simulator (sim_utci.py) and the
Grasshopper check definition. Pure Python: runs in CPython 3 and IronPython 2.7.
"""
from __future__ import division
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))
import courtyard_gen as cg  # noqa: E402

EPW_FILE = os.path.join(ROOT, "weather", "EGY_IK_Alexandria-Nozha.Intl.AP.623180_TMYx.2009-2023.epw")
SAMPLES = os.environ.get("SIM_SAMPLES") or os.path.join(ROOT, "generator", "design_samples_all.csv")
SITE_JSON = os.path.join(ROOT, "site_data", "grandview_traced.json")

MONTH, DAY = 7, 15
HOURS = list(range(8, 19))   # 08:00-18:00 inclusive
PEAK_HOUR = 14
GRID = 1.0            # m
Z_EYE = 1.5           # m, pedestrian height
TREE_BASE = 3.0       # m, canopy base above ground
TREE_TAU = float(os.environ.get("SIM_TREE_TAU", "0.2"))  # canopy transmittance; 0 = opaque (Ladybug context)
TREE_REACH = 30.0     # m, ignore a canopy for receptors further away (small solid angle)
ALB_GRASS, ALB_WATER = 0.25, 0.07
WALL_DT = 4.0         # K, mean wall surface temperature above air
K_WIND = {"O": 0.5, "U": 0.7, "Linear": 0.8}


def load_site():
    import json
    return [tuple(q) for q in json.load(open(SITE_JSON))["site_outline_xy"]]


def scenario_params(row):
    p = {v[0]: (row[v[0]] if v[0] == "typology" else float(row[v[0]])) for v in cg.VARIABLES}
    p["floors"] = int(p["floors"])
    return p


def surface_temps(ta, ghi, albedo, sun):
    """Ground surface temperature shortcut: sunlit rise ~ absorbed solar / 30 W/m2K."""
    dry_rise = (1 - albedo) * ghi / 30.0
    return ta + 3.0 + sun * (dry_rise - 3.0)


def ground_temp(kind, ta, ghi, albedo, sun):
    if kind == "water":
        return ta - 1.0
    if kind == "grass":
        return ta + sun * (1 - ALB_GRASS) * ghi / 30.0 * 0.35   # evapotranspiration damps the rise
    return surface_temps(ta, ghi, albedo, sun)


def surrounding_temp(kind, ta, ghi, albedo, sun, svf):
    """View-weighted temperature of ground (lower half) and walls (non-sky upper half)."""
    tg = ground_temp(kind, ta, ghi, albedo, sun)
    tw = ta + WALL_DT
    wg, ww = 0.5, 0.5 * (1 - svf)
    return (wg * tg + ww * tw) / (wg + ww)


def ground_albedo(kind, paving_albedo):
    return {"grass": ALB_GRASS, "water": ALB_WATER}.get(kind, paving_albedo)


def pedestrian_wind(ws10, typ, hw):
    return max(0.5, ws10 * (Z_EYE / 10.0) ** 0.33 * K_WIND[typ] / (1 + 0.25 * hw))


def receptors(module):
    """1 m grid receptor points (x, y) inside a courtyard and their ground kind."""
    court = module["court"]
    xs = [p[0] for p in court]
    ys = [p[1] for p in court]
    pts, kind = [], []
    x = math.floor(min(xs)) + GRID / 2
    while x < max(xs):
        y = math.floor(min(ys)) + GRID / 2
        while y < max(ys):
            if cg.point_in_poly((x, y), court):
                k = "paving"
                if module["water"] and cg.point_in_poly((x, y), module["water"]):
                    k = "water"
                elif module["grass"] and cg.point_in_poly((x, y), module["grass"]):
                    k = "grass"
                pts.append((x, y))
                kind.append(k)
            y += GRID
        x += GRID
    return pts, kind


def scenario_receptors(g):
    pts, kinds = [], []
    for m in g["modules"]:
        a, b = receptors(m)
        pts += a
        kinds += b
    return pts, kinds


def buildable(site):
    """Site convex hull inset by the setback (same area the generator builds in)."""
    return cg.inset_convex(cg.convex_hull(site), cg.SETBACK)


def open_ground(build, footprints, courts=None):
    """1 m receptors on all open ground: inside the buildable polygon, outside every footprint.
    Returns points, ground kind per point and whether the point lies in a courtyard.
    Landscape (grass / water) exists only inside courtyards, as defined in the paper (Table 1)."""
    xs = [p[0] for p in build]
    ys = [p[1] for p in build]
    pts, kinds, in_court = [], [], []
    x = math.floor(min(xs)) + GRID / 2
    while x < max(xs):
        y = math.floor(min(ys)) + GRID / 2
        while y < max(ys):
            q = (x, y)
            if cg.point_in_poly(q, build) and not any(cg.point_in_poly(q, f) for f in footprints):
                k, c = "paving", False
                for m in courts or []:
                    if cg.point_in_poly(q, m["court"]):
                        c = True
                        if m["water"] and cg.point_in_poly(q, m["water"]):
                            k = "water"
                        elif m["grass"] and cg.point_in_poly(q, m["grass"]):
                            k = "grass"
                        break
                pts.append(q)
                kinds.append(k)
                in_court.append(c)
            y += GRID
        x += GRID
    return pts, kinds, in_court
