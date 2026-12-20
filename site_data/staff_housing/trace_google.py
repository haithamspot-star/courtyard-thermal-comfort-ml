"""Teaching Staff Housing buildings from Google Maps (replaces the earlier Esri/Bing traces).

Source: Google map tiles z20 (building footprints, staff_google_map_z20.png) checked on Google satellite z20
(staff_google_z20.png); both images cover z20 pixels (2*ox + 900, 2*oy + 800) onwards of the z19 picture.
The Google images are not redistributed with this repository; staff_geometry.json holds the traced result.
- 9 separate 12-floor towers, all the same H-plan: two 26.5 x 8 m wings joined by an 8.5 x 6 m core,
  with a 13 x 2 m stair/lift projection on each outer face (measured on the map footprints at 1 m).
- 8 tower centres from the map footprints; the middle tower of the middle row is missing on the map and is placed
  by template matching the satellite roofs (its offset from tower 4 agrees with the other towers to ~1 m).
- Mosque and its two side buildings from the map footprints.
Writes staff_geometry.json (picture-coordinate metres, lower-left of the z19 photo = 0,0).
Run from the project root: python site_data/staff_housing/trace_google.py"""
import json, math, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from shapely.geometry import Polygon, MultiPoint

HERE = os.path.dirname(os.path.abspath(__file__))
g = json.load(open(os.path.join(HERE, "staff_z19_georef.json")))
GEO = os.path.join(HERE, "staff_geometry.json")
out = json.load(open(GEO))
MPP, H = g["m_per_px"], g["size"][1]
M20 = MPP / 2.0
CROP = (900, 800)                    # z20 offset of the map / satellite crops inside the z19 picture (x2)

FLOORS, FH = 12, 3.2
ANGLE = 35.5                         # deg, tower u axis in image coords (clockwise from +x, y down)
MISSING_FROM_T4 = (257, 55)          # z20 px, satellite match offset of the missing tower from map tower 4
MOSQUE = {"Mosque": (16, 8.0), "Mosque side W": (14, 4.0), "Mosque side N": (12, 4.0)}  # map label, height m (confirmed by user)
TOWER_LABELS = (2, 3, 4, 7, 13, 17, 19, 20)
PLAN = [(-6.5, -13), (6.5, -13), (6.5, -11), (13.25, -11), (13.25, -3), (4.25, -3), (4.25, 3), (13.25, 3),
        (13.25, 11), (6.5, 11), (6.5, 13), (-6.5, 13), (-6.5, 11), (-13.25, 11), (-13.25, 3), (-4.25, 3),
        (-4.25, -3), (-13.25, -3), (-13.25, -11), (-6.5, -11)]


def to_m(x20, y20):
    """Crop z20 pixel -> picture metres."""
    return (round((CROP[0] + x20) / 2.0 * MPP, 3), round((H - (CROP[1] + y20) / 2.0) * MPP, 3))


mp = np.asarray(Image.open(os.path.join(HERE, "staff_google_map_z20.png")).convert("RGB"), int)
lab, _ = ndi.label(np.abs(mp - mp[5, -10]).sum(-1) > 6)


def top_face(L):
    cols, cnt = np.unique(mp[lab == L].reshape(-1, 3), axis=0, return_counts=True)
    ys, xs = np.nonzero((lab == L) & (np.abs(mp - cols[cnt.argmax()]).sum(-1) < 6))
    return xs, ys


centres = {L: tuple(np.mean(v) for v in top_face(L)) for L in TOWER_LABELS}
centres["mid"] = (centres[4][0] + MISSING_FROM_T4[0], centres[4][1] + MISSING_FROM_T4[1])

a = math.radians(ANGLE)
ca, sa = math.cos(a), math.sin(a)
towers = {}
for k, (cx, cy) in enumerate(sorted(centres.values(), key=lambda c: (round(c[1] / 230), c[0])), 1):
    towers["T%d" % k] = [to_m(cx + (u * ca - v * sa) / M20, cy + (u * sa + v * ca) / M20) for u, v in PLAN]

mosque = {}
for name, (L, h) in MOSQUE.items():
    xs, ys = top_face(L)
    hull = MultiPoint([to_m(x, y) for x, y in zip(xs[::7], ys[::7])]).convex_hull.minimum_rotated_rectangle
    mosque[name] = {"pts": [(round(x, 3), round(y, 3)) for x, y in list(hull.exterior.coords)[:-1]], "height_m": h}

out["towers"] = towers
out["buildings"] = {k: {"pts": v, "height_m": FLOORS * FH, "floors": FLOORS} for k, v in towers.items()}
out["buildings"].update({k: {"pts": v["pts"], "height_m": v["height_m"], "floors": 1} for k, v in mosque.items()})
out["bases"] = {k: v["pts"] for k, v in out["buildings"].items()}
for key in ("roofs", "annex", "heights", "lean_m"):
    out.pop(key, None)
out["tower_plan"] = {"plan_local_m": PLAN, "angle_deg_image": ANGLE, "floors": FLOORS, "floor_height_m": FH,
                     "footprint_m2": round(Polygon(PLAN).area, 1),
                     "source": "Google map footprints z20, checked on Google satellite z20"}

# site boundary: the OSM outline, with any edge that a building crosses pushed outwards (parallel) until every
# building is MARGIN inside it. Near-collinear OSM vertices are dropped first so edge intersections stay stable.
MARGIN = 2.0
osm = [tuple(p) for p in (out.get("outline_osm") or out["outline"])]
out["outline_osm"] = osm


def simplify(P, tol_deg=6.0):
    keep = []
    for i in range(len(P)):
        a, b, c = P[i - 1], P[i], P[(i + 1) % len(P)]
        t1 = math.atan2(b[1] - a[1], b[0] - a[0]); t2 = math.atan2(c[1] - b[1], c[0] - b[0])
        if abs((math.degrees(t2 - t1) + 180) % 360 - 180) > tol_deg:
            keep.append(b)
    return keep


poly = simplify(osm)
cx = sum(p[0] for p in poly) / len(poly); cy = sum(p[1] for p in poly) / len(poly)
pts = [q for b in out["buildings"].values() for q in b["pts"]]
lines = []
for i in range(len(poly)):
    a, b = poly[i], poly[(i + 1) % len(poly)]
    ex, ey = b[0] - a[0], b[1] - a[1]
    L = math.hypot(ex, ey); ex, ey = ex / L, ey / L
    nx, ny = -ey, ex
    if (cx - a[0]) * nx + (cy - a[1]) * ny > 0:
        nx, ny = -nx, -ny
    # only points that lie alongside this edge count
    near = [q for q in pts if -2 <= (q[0] - a[0]) * ex + (q[1] - a[1]) * ey <= L + 2]
    reach = max([(q[0] - a[0]) * nx + (q[1] - a[1]) * ny for q in near] or [-1e9])
    sh = reach + MARGIN if reach > -MARGIN else 0.0
    lines.append(((a[0] + nx * sh, a[1] + ny * sh), (ex, ey), sh))


def meet(l1, l2):
    (p, d), (q, e) = l1[:2], l2[:2]
    den = d[0] * e[1] - d[1] * e[0]
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (round(p[0] + t * d[0], 3), round(p[1] + t * d[1], 3))


out["outline"] = [meet(lines[i - 1], lines[i]) for i in range(len(lines))]
site = Polygon(out["outline"])
moved = ["edge %d: %.1f m" % (i, l[2]) for i, l in enumerate(lines) if l[2] > 0]
outside = [k for k, b in out["buildings"].items() if not site.contains(Polygon(b["pts"]))]
print("boundary edges moved:", moved or "none")
json.dump(out, open(GEO, "w"), indent=1)
fp = sum(Polygon(b["pts"]).area for b in out["buildings"].values())
print("towers %d x %.0f m2; site %.0f m2; footprint %.0f m2 (%.0f %%); FAR %.2f; outside OSM outline: %s"
      % (len(towers), Polygon(PLAN).area, site.area, fp, 100 * fp / site.area,
         len(towers) * Polygon(PLAN).area * FLOORS / site.area, outside or "none"))
