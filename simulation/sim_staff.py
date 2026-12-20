"""Headless daytime-UTCI simulation of Teaching Staff Housing courtyard designs (Ladybug Tools Python SDK).

Same method and parameters as the Grasshopper definition Staff_Courtyard_Designer.gh:
  * test points on the open ground (1 m grid by default), person 1.8 m (ray-test point at body mid-height)
  * sky view (145 Tregenza patches, Ladybug weights) and hourly direct-sun exposure by ray casting against
    the fixed buildings, tree crowns, pergolas and parking canopies (all opaque)
  * surrounding surface temperature and wind from staff_physics.py
  * MRT: ladybug_comfort.solarcal.outdoor_sky_heat_exch (ASHRAE 55 SolarCal + sky-exposure long-wave)
  * UTCI: ladybug_comfort.utci.universal_thermal_climate_index
All physical parameters come from staff_physics.py (the single source used by every script).

Run with the Ladybug Tools Python (numpy included):
  C:/Users/Hello/ladybug_tools/python/python.exe -I simulation/sim_staff.py --out simulation/results_staff.csv
Options:
  --samples CSV   designs to simulate (default generator/design_samples_staff.csv); needs an id column
  --designs JSON  instead of --samples: list of {"id": ..., <variables>}; id "baseline" = existing site
  --ids 1,2,3     only these ids       --step N   test-point spacing in m (default 1)
  --dump DIR      also save per-point results (npz) for maps
  --set K=V,...   override staff_physics constants (sensitivity runs), e.g. --set WALL_DT=6,ALB_ASPHALT=0.18
  --trunks 1      include tree trunks in the ray test (to reproduce older Grasshopper runs)
Rows already present in --out are skipped, so an interrupted batch can be resumed.
"""
from __future__ import division
import argparse, csv, json, math, os, sys, time
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "generator"))
import staff_physics as ph  # noqa: E402
import staff_courtyard_gen as sg  # noqa: E402

from ladybug.epw import EPW  # noqa: E402
from ladybug.sunpath import Sunpath  # noqa: E402
from ladybug.viewsphere import view_sphere  # noqa: E402
from ladybug_comfort.solarcal import outdoor_sky_heat_exch  # noqa: E402
from ladybug_comfort.utci import universal_thermal_climate_index  # noqa: E402

EPW_FILE = os.path.join(ROOT, "weather", ph.EPW_NAME)
FIELDS = ["id", "utci_mean", "utci_14", "utci_p90", "utci_max_hour", "utci_ped_mean", "utci_park_mean",
          "pct_ph_ge32", "pct_ph_ge38", "pct_pts_ge38_14", "pct_pts_ge32_14", "mrt_mean", "sun_frac",
          "svf", "n_points", "sec"]


# ---------------------------------------------------------------- climate
def climate():
    """Hourly conditions for ph.HOURS on the design day (EPW records + sun position)."""
    e = EPW(EPW_FILE)
    sp = Sunpath.from_location(e.location)
    idx = {(d.month, d.day, d.hour): i for i, d in enumerate(e.dry_bulb_temperature.datetimes)}
    out = []
    for h in ph.HOURS:
        k = idx[(ph.MONTH, ph.DAY, h)]
        sun = sp.calculate_sun(ph.MONTH, ph.DAY, h)
        v = sun.sun_vector_reversed
        out.append({"hour": h, "ta": e.dry_bulb_temperature[k], "rh": e.relative_humidity[k],
                    "ws10": e.wind_speed[k], "dni": e.direct_normal_radiation[k],
                    "dhi": e.diffuse_horizontal_radiation[k],
                    "ir": e.horizontal_infrared_radiation_intensity[k],
                    "alt": sun.altitude, "az": sun.azimuth, "vec": (v.x, v.y, v.z)})
    return out


# ---------------------------------------------------------------- ray casting (all obstacles opaque unless tau set)
def prisms_blocked(P, z0, D, prisms):
    """Boolean (n_pts, n_dirs): the ray from (P, z0) along D hits an extruded outline (any polygon, height H).
    The test points lie outside every outline, so the first edge crossing is the entry point; the ray is blocked
    when it is still below the roof there."""
    n, m = len(P), len(D)
    blk = np.zeros((n, m), bool)
    dx, dy, dz = D[:, 0][None, :], D[:, 1][None, :], D[:, 2][None, :]
    px, py = P[:, 0][:, None], P[:, 1][:, None]
    for poly, H in prisms:
        tmin = np.full((n, m), np.inf)
        k = len(poly)
        for i in range(k):
            a, b = poly[i], poly[(i + 1) % k]
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = dx * ey - dy * ex
            apx, apy = a[0] - px, a[1] - py
            with np.errstate(divide="ignore", invalid="ignore"):
                t = (apx * ey - apy * ex) / den
                s = (apx * dy - apy * dx) / den
            ok = (np.abs(den) > 1e-12) & (t > 0) & (s >= 0) & (s <= 1)
            tmin = np.where(ok, np.minimum(tmin, t), tmin)
        blk |= (z0 + tmin * dz) < H
    return blk


def trees_blocked(P, z0, D, trees, trunks):
    """Boolean (n_pts, n_dirs): ray hits a spherical crown (centre at TREE_BASE + r) or, optionally, a trunk."""
    n, m = len(P), len(D)
    blk = np.zeros((n, m), bool)
    tan_min = math.tan(math.asin(max(1e-3, float(D[:, 2].min()))))
    a2 = D[:, 0] ** 2 + D[:, 1] ** 2
    for x, y, r in trees:
        zc = ph.TREE_BASE + r
        ox, oy = P[:, 0] - x, P[:, 1] - y
        d2 = ox * ox + oy * oy
        reach = (zc + r - z0) / tan_min + r
        sel = np.nonzero(d2 < reach * reach)[0]
        if not len(sel):
            continue
        oc = np.stack([ox[sel], oy[sel], np.full(len(sel), z0 - zc)], 1)
        bq = oc @ D.T
        cq = (oc ** 2).sum(1)[:, None] - r * r
        disc = bq * bq - cq
        hit = (disc > 0) & ((-bq + np.sqrt(np.maximum(disc, 0))) > 0)
        if trunks:
            bh = ox[sel, None] * D[None, :, 0] + oy[sel, None] * D[None, :, 1]
            ch = d2[sel, None] - ph.TRUNK_RADIUS ** 2
            disc2 = bh * bh - a2[None, :] * ch
            sq = np.sqrt(np.maximum(disc2, 0))
            with np.errstate(divide="ignore", invalid="ignore"):
                t_in = (-bh - sq) / a2[None, :]
                t_out = (-bh + sq) / a2[None, :]
            outside = (disc2 > 0) & (t_in > 0) & (z0 + t_in * D[None, :, 2] < ph.TREE_BASE)
            inside = (ch < 0) & ((a2[None, :] < 1e-12) | (z0 + t_out * D[None, :, 2] < ph.TREE_BASE))
            hit |= outside | inside
        blk[sel] |= hit
    return blk


def canopy_blocked(P, z0, D, canopy_cells, height):
    """Boolean (n_pts, n_dirs): ray crosses a 1 m canopy cell at the canopy height."""
    if not canopy_cells:
        return np.zeros((len(P), len(D)), bool)
    xs = np.array([c[0] for c in canopy_cells])
    ys = np.array([c[1] for c in canopy_cells])
    x0, y0 = math.floor(xs.min()) - 1, math.floor(ys.min()) - 1
    W, Hh = int(math.floor(xs.max()) - x0 + 3), int(math.floor(ys.max()) - y0 + 3)
    R = np.zeros((W, Hh), bool)
    R[np.floor(xs - x0).astype(int), np.floor(ys - y0).astype(int)] = True
    t = (height - z0) / D[:, 2]
    hx = P[:, 0][:, None] + t[None, :] * D[:, 0][None, :]
    hy = P[:, 1][:, None] + t[None, :] * D[:, 1][None, :]
    ix = np.floor(hx - x0).astype(int)
    iy = np.floor(hy - y0).astype(int)
    ok = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < Hh)
    out = np.zeros(ix.shape, bool)
    out[ok] = R[ix[ok], iy[ok]]
    return out


# ---------------------------------------------------------------- one design
def simulate(row, G):
    cells_all, sel, P, z0, D, W, ns, vis_b = G["cells"], G["sel"], G["P"], G["z0"], G["D"], G["W"], G["ns"], G["vis_b"]
    CL = G["C"]
    if str(row["id"]) == "baseline":
        # existing site: the whole open ground is asphalt used for driving and parking, no trees, no shade
        kinds = ["parking"] * len(sel)
        trees, canopies, pav_alb = [], [], ph.ALB_ASPHALT
    else:
        p = dict((n, int(float(row[n])) if k == "cat" else float(row[n])) for n, lo, hi, k in sg.VARIABLES)
        g = sg.generate(p, G["site"])
        if str(row.get("no_park_shade", "0")) in ("1", "1.0", "True"):
            g["canopies"] = [c for c in g["canopies"] if c[2] != "parking"]
        kinds = [g["cells"][i][2] for i in sel]
        trees, canopies, pav_alb = g["trees"], g["canopies"], p["paving_albedo"]
    blocked = vis_b.copy()
    if trees:
        tb = trees_blocked(P, z0, D, trees, G["trunks"])
        if ph.TREE_TRANSMISSIVITY > 0:
            vis = np.where(blocked, 0.0, np.where(tb, ph.TREE_TRANSMISSIVITY, 1.0))
        else:
            blocked |= tb
            vis = None
    else:
        vis = None
    cb = canopy_blocked(P, z0, D, canopies, sg.CANOPY_H)
    if vis is None:
        vis = (~(blocked | cb)).astype(float)
    else:
        vis = np.where(cb, 0.0, vis)
    svf = (vis[:, :ns] * W[None, :]).sum(1) / 145.0
    sun = vis[:, ns:]                                  # (n_pts, n_hours)

    n, nh = len(P), len(CL)
    U = np.empty((nh, n))
    M = np.empty((nh, n))
    alb = [ph.cell_albedo(k, pav_alb) for k in kinds]
    tk = [ph.thermal_kind(k) for k in kinds]
    for h, C in enumerate(CL):
        ghi = C["dni"] * math.sin(math.radians(C["alt"])) + C["dhi"]
        vw = ph.utci_wind(C["ws10"])
        tw = ph.facade_temp(C["ta"], C["dni"], C["dhi"], ghi, C["vec"])
        ta, rh, ir, dhi, dni, alt = C["ta"], C["rh"], C["ir"], C["dhi"], C["dni"], C["alt"]
        for i in range(n):
            s, v = float(sun[i, h]), float(svf[i])
            ta_i = ta - ph.EVAP_AIR_DT if tk[i] in ("grass", "water") else ta
            t_srf = ph.surrounding_temp(tk[i], ta_i, ghi, alb[i], s, v, tw)
            r = outdoor_sky_heat_exch(t_srf, ir, dhi, dni, alt, sky_exposure=v, fract_exposed=s,
                                      floor_reflectance=alb[i], posture=ph.POSTURE, sharp=ph.SHARP,
                                      body_absorptivity=ph.BODY_ABSORPTIVITY, body_emissivity=ph.BODY_EMISSIVITY)
            M[h, i] = r["mrt"]
            U[h, i] = universal_thermal_climate_index(ta_i, M[h, i], vw, rh)

    pk = ph.HOURS.index(ph.PEAK_HOUR)
    u_pt = U.mean(0)
    park = np.array([k == "parking" for k in kinds])
    out = {"id": row["id"],
           "utci_mean": round(float(U.mean()), 4),                     # main result: all open ground, 08-18 h
           "utci_14": round(float(U[pk].mean()), 4),
           "utci_p90": round(float(np.percentile(u_pt, 90)), 4),
           "utci_max_hour": round(float(U.mean(1).max()), 4),
           "utci_ped_mean": round(float(U[:, ~park].mean()), 4) if (~park).any() else "",
           "utci_park_mean": round(float(U[:, park].mean()), 4) if park.any() else "",
           "pct_ph_ge32": round(float((U >= 32).mean() * 100), 3),     # point-hours in strong heat stress or worse
           "pct_ph_ge38": round(float((U >= 38).mean() * 100), 3),     # point-hours in very strong heat stress or worse
           "pct_pts_ge38_14": round(float((U[pk] >= 38).mean() * 100), 3),
           "pct_pts_ge32_14": round(float((U[pk] >= 32).mean() * 100), 3),
           "mrt_mean": round(float(M.mean()), 4),
           "sun_frac": round(float(sun.mean()), 4),
           "svf": round(float(svf.mean()), 4),
           "n_points": n}
    if G["dump"]:
        np.savez_compressed(os.path.join(G["dump"], "pts_%s.npz" % row["id"]), x=P[:, 0], y=P[:, 1],
                            kind=np.array(kinds), utci_day=u_pt, utci_14=U[pk], mrt_14=M[pk], svf=svf,
                            sun=sun.mean(1), utci_hour_mean=U.mean(1), mrt_hour_mean=M.mean(1), U=U.astype("f4"),
                            trees=np.array(trees, float).reshape(-1, 3),
                            canopies=np.array([(c[0], c[1], c[2] == "parking") for c in canopies], float).reshape(-1, 3))
    return out


# ---------------------------------------------------------------- batch
_G = {}


def _init(step, dump, overrides, trunks):
    for k, v in overrides.items():
        setattr(ph, k, v)
    site = sg.load_site()
    cells = sg.base_grid(site)
    sel = [i for i, c in enumerate(cells) if int(c["x"]) % step == 0 and int(c["y"]) % step == 0]
    P = np.array([(cells[i]["x"], cells[i]["y"]) for i in sel], float)
    z0 = ph.sample_height()
    C = climate()
    SKY = np.array([(v.x, v.y, v.z) for v in view_sphere.tregenza_dome_vectors])
    D = np.vstack([SKY, np.array([c["vec"] for c in C])])
    blds = json.load(open(sg.SITE_JSON))["buildings"]
    prisms = [([tuple(q) for q in b["pts"]], b["height_m"]) for b in blds.values()]
    _G.update(site=site, cells=cells, sel=sel, P=P, z0=z0, C=C, D=D, ns=len(SKY),
              W=np.array(view_sphere.dome_patch_weights(1)), vis_b=prisms_blocked(P, z0, D, prisms),
              dump=dump, trunks=trunks)


def _run(row):
    t0 = time.time()
    try:
        r = simulate(row, _G)
        r["sec"] = round(time.time() - t0, 1)
        return r
    except Exception as ex:                      # keep the batch going; failed ids are reported and can be rerun
        import traceback
        return {"id": row["id"], "error": traceback.format_exc()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", default=os.path.join(ROOT, "generator", "design_samples_staff.csv"))
    ap.add_argument("--designs")
    ap.add_argument("--out", default=os.path.join(HERE, "results_staff.csv"))
    ap.add_argument("--ids", default="")
    ap.add_argument("--step", type=int, default=ph.GRID_STEP_BATCH)
    ap.add_argument("--workers", type=int, default=max(1, os.cpu_count() - 2))
    ap.add_argument("--dump")
    ap.add_argument("--set", default="")
    ap.add_argument("--trunks", type=int, default=int(ph.TRUNKS_IN_RAY_TEST))
    a = ap.parse_args()
    overrides = dict((kv.split("=")[0], float(kv.split("=")[1])) for kv in a.set.split(",") if kv.strip())
    rows = json.load(open(a.designs)) if a.designs else list(csv.DictReader(open(a.samples)))
    only = set(x.strip() for x in a.ids.split(",") if x.strip())
    done = set()
    if os.path.exists(a.out):
        done = set(r["id"] for r in csv.DictReader(open(a.out)))
    todo = [r for r in rows if str(r["id"]) not in done and (not only or str(r["id"]) in only)]
    if a.dump and not os.path.isdir(a.dump):
        os.makedirs(a.dump)
    print("todo %d | step %d m | workers %d | overrides %s | out %s" % (len(todo), a.step, a.workers, overrides, a.out), flush=True)
    new = not os.path.exists(a.out)
    f = open(a.out, "a", newline="")
    w = csv.DictWriter(f, fieldnames=FIELDS)
    if new:
        w.writeheader()
    t0, n, errs = time.time(), 0, 0
    with Pool(min(a.workers, max(1, len(todo))), initializer=_init, initargs=(a.step, a.dump, overrides, bool(a.trunks))) as pool:
        for r in pool.imap_unordered(_run, todo):
            if "error" in r:
                errs += 1
                print("ERROR", r["id"], r["error"], flush=True)
                continue
            w.writerow(r)
            f.flush()
            n += 1
            if n % 50 == 0 or n == len(todo):
                el = time.time() - t0
                print("progress %d/%d  %.0f s elapsed  eta %.0f s" % (n, len(todo), el, el / n * (len(todo) - n)), flush=True)
    f.close()
    print("finished %d, errors %d, total %.0f s" % (n, errs, time.time() - t0), flush=True)
