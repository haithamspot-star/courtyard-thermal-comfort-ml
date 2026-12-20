"""Staff Prep: surrounding surface temperature per point and hour, and the wind prepared as UTCI expects it.
All formulas and constants come from simulation/staff_physics.py (shared with the batch simulator).
Inputs:  root, location, period, dbt, rh, ws, dnr, dhr, hir (EPW collections),
         fract (list, LB Human to Sky fract_body_exp), svf (list, sky_exposure), kinds (list),
         alb (list, ground albedo per point)
Outputs: ta_f, rh_f, wind_f, dnr_f, dhr_f, hir_f, fract_f (list), srf_t (list)
"""
import sys, os, math

if not root:                         # empty root: the project folder is the parent of this .gh file's folder
    root = os.path.dirname(os.path.dirname(ghenv.Component.OnPingDocument().FilePath))
sys.path.insert(0, os.path.join(root, "simulation"))
# Ladybug's Python libraries (the Rhino 8 IronPython 2 component does not add them by itself)
lb_lib = os.path.join(os.path.expanduser("~"), "ladybug_tools", "python", "Lib", "site-packages")
if os.path.isdir(lb_lib) and lb_lib not in sys.path:
    sys.path.append(lb_lib)
import staff_physics as ph
reload(ph)
from ladybug.sunpath import Sunpath

if not (fract and fract[0] is not None and dbt is not None):
    print('waiting: set run_utci = True to simulate')
else:
    f = lambda c: c.filter_by_analysis_period(period)
    ta_f, rh_f, dnr_f, dhr_f, hir_f = f(dbt), f(rh), f(dnr), f(dhr), f(hir)
    fract_f = [f(c) for c in fract]

    # built from numbers: the location object comes from the Ladybug components (separate module copy)
    sp = Sunpath(location.latitude, location.longitude, location.time_zone)
    suns = [sp.calculate_sun(d.month, d.day, d.hour) for d in ta_f.datetimes]
    alts = [s.altitude for s in suns]
    vecs = [(s.sun_vector_reversed.x, s.sun_vector_reversed.y, s.sun_vector_reversed.z) for s in suns]
    ghi = [n * math.sin(math.radians(a)) + d for n, d, a in zip(dnr_f.values, dhr_f.values, alts)]
    # facade temperature per hour, Eq. 1d (same call as the batch simulator)
    tws = [ph.facade_temp(t, n, d, g, v) for t, n, d, g, v in zip(ta_f.values, dnr_f.values, dhr_f.values, ghi, vecs)]

    w = f(ws).duplicate()
    # airport wind (10 m) -> wind at the person (ASHRAE Fundamentals ch. 24 profile) -> UTCI '10 m' wind (x 1.5)
    w.values = [ph.utci_wind(v) for v in w.values]
    wind_f = w

    srf_t = []
    for k, fr, s, a in zip(kinds, fract_f, svf, alb):
        c = ta_f.duplicate()
        c.values = [ph.surrounding_temp(k, t, g, a, sun, s, tw)
                    for t, g, sun, tw in zip(ta_f.values, ghi, fr.values, tws)]
        srf_t.append(c)
    print("%d hours x %d points" % (len(ta_f), len(srf_t)))
