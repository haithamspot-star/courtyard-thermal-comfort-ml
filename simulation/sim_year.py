"""Daytime-mean UTCI of chosen designs on every day of the weather file (08:00-18:00), same method as sim_staff.py.
Usage: lbpy -I simulation/sim_year.py --designs ml/runs/year_designs.json --out ml/runs/year.csv
Rows: design id, month, day, utci_mean, pct_ph_ge38, pct_ph_ge32, air_max, ghi_kwh (08-18 h).
"""
from __future__ import division
import argparse, csv, json, math, os, sys, time
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sim_staff as ss
import staff_physics as ph
import staff_courtyard_gen as sg
from ladybug.epw import EPW
from ladybug.sunpath import Sunpath
from ladybug.viewsphere import view_sphere
from ladybug_comfort.solarcal import outdoor_sky_heat_exch
from ladybug_comfort.utci import universal_thermal_climate_index

G = {}


def day_climate(e, sp, idx, m, d):
    out = []
    for h in ph.HOURS:
        k = idx[(m, d, h)]
        sun = sp.calculate_sun(m, d, h)
        v = sun.sun_vector_reversed
        up = sun.altitude > 0
        out.append({"hour": h, "ta": e.dry_bulb_temperature[k], "rh": e.relative_humidity[k], "ws10": e.wind_speed[k],
                    "dni": e.direct_normal_radiation[k] if up else 0.0, "dhi": e.diffuse_horizontal_radiation[k],
                    "ghi": e.global_horizontal_radiation[k], "ir": e.horizontal_infrared_radiation_intensity[k],
                    "alt": sun.altitude, "up": up, "vec": (v.x, v.y, v.z) if up else (0.0, 0.0, 1.0)})
    return out


def init():
    G["site"] = sg.load_site()
    cells = sg.base_grid(G["site"])
    G["cells"] = cells
    G["P"] = np.array([(c["x"], c["y"]) for c in cells], float)
    G["z0"] = ph.sample_height()
    G["SKY"] = np.array([(v.x, v.y, v.z) for v in view_sphere.tregenza_dome_vectors])
    G["W"] = np.array(view_sphere.dome_patch_weights(1))
    G["e"] = EPW(ss.EPW_FILE)
    G["sp"] = Sunpath.from_location(G["e"].location)
    G["idx"] = {(d.month, d.day, d.hour): i for i, d in enumerate(G["e"].dry_bulb_temperature.datetimes)}
    G["prisms"] = [([tuple(q) for q in b["pts"]], b["height_m"]) for b in json.load(open(sg.SITE_JSON))["buildings"].values()]


def run(task):
    row, days = task
    try:
        P, z0, SKY, W = G["P"], G["z0"], G["SKY"], G["W"]
        if str(row["id"]) == "baseline":
            kinds = ["parking"] * len(P); trees, canopies, pav = [], [], ph.ALB_ASPHALT
        else:
            p = dict((n, int(float(row[n])) if k == "cat" else float(row[n])) for n, lo, hi, k in sg.VARIABLES)
            g = sg.generate(p, G["site"])
            kinds = [c[2] for c in g["cells"]]
            trees, canopies, pav = g["trees"], g["canopies"], p["paving_albedo"]
        alb = [ph.cell_albedo(k, pav) for k in kinds]
        tk = [ph.thermal_kind(k) for k in kinds]
        ns = len(SKY)

        def blocked(D):
            b = ss.prisms_blocked(P, z0, D, G["prisms"])
            if trees:
                b |= ss.trees_blocked(P, z0, D, trees, False)
            b |= ss.canopy_blocked(P, z0, D, canopies, sg.CANOPY_H)
            return b

        svf = ((~blocked(SKY)).astype(float) * W[None, :]).sum(1) / 145.0
        res = []
        for (m, d) in days:
            C = day_climate(G["e"], G["sp"], G["idx"], m, d)
            D = np.array([c["vec"] for c in C])
            sun = (~blocked(D)).astype(float) * np.array([1.0 if c["up"] else 0.0 for c in C])[None, :]
            U = np.empty((len(C), len(P)))
            for h, c in enumerate(C):
                ghi = c["dni"] * math.sin(math.radians(max(c["alt"], 0.0))) + c["dhi"]
                vw = ph.utci_wind(c["ws10"])
                tw = ph.facade_temp(c["ta"], c["dni"], c["dhi"], ghi, c["vec"])
                for i in range(len(P)):
                    s, v = float(sun[i, h]), float(svf[i])
                    ts = ph.surrounding_temp(tk[i], c["ta"], ghi, alb[i], s, v, tw)
                    r = outdoor_sky_heat_exch(ts, c["ir"], c["dhi"], c["dni"], max(c["alt"], 0.0), sky_exposure=v, fract_exposed=s,
                                              floor_reflectance=alb[i], posture=ph.POSTURE, sharp=ph.SHARP,
                                              body_absorptivity=ph.BODY_ABSORPTIVITY, body_emissivity=ph.BODY_EMISSIVITY)
                    U[h, i] = universal_thermal_climate_index(c["ta"], r["mrt"], vw, c["rh"])
            res.append({"id": row["id"], "month": m, "day": d, "utci_mean": round(float(U.mean()), 4),
                        "pct_ph_ge38": round(float((U >= 38).mean() * 100), 3), "pct_ph_ge32": round(float((U >= 32).mean() * 100), 3),
                        "air_max": max(c["ta"] for c in C), "ghi_kwh": round(sum(c["ghi"] for c in C) / 1000.0, 3)})
        return res
    except Exception:
        import traceback
        return [{"error": traceback.format_exc()}]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--designs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--chunk", type=int, default=12)
    ap.add_argument("--workers", type=int, default=max(1, os.cpu_count() - 2))
    a = ap.parse_args()
    rows = json.load(open(a.designs))
    e = EPW(ss.EPW_FILE)
    alldays = sorted(set((d.month, d.day) for d in e.dry_bulb_temperature.datetimes))
    tasks = [(r, alldays[i:i + a.chunk]) for r in rows for i in range(0, len(alldays), a.chunk)]
    print("tasks", len(tasks), flush=True)
    t0 = time.time()
    with open(a.out, "w", newline="") as f, Pool(a.workers, initializer=init) as pool:
        w = csv.DictWriter(f, fieldnames=["id", "month", "day", "utci_mean", "pct_ph_ge38", "pct_ph_ge32", "air_max", "ghi_kwh"])
        w.writeheader()
        for n, res in enumerate(pool.imap_unordered(run, tasks)):
            for r in res:
                if "error" in r:
                    print(r["error"], flush=True)
                else:
                    w.writerow(r)
            f.flush()
            if n % 10 == 0:
                print("task %d/%d %.0f s" % (n + 1, len(tasks), time.time() - t0), flush=True)
    print("done", time.time() - t0)
