"""Candidate surface-parking layout for the Teaching Staff Housing site (run once; the buildings are fixed).

Packs rows of 90-degree bays (2.5 x 5 m, Egyptian/common standard) on both sides of 6 m two-way aisles into the
open ground: inside the site boundary, outside every building plus a 2 m paved apron. Rows run at ROW_ANGLE
(perpendicular to the towers' long axis, which packed the most bays). Each row module is placed greedily from
south-west to north-east, nudged up to 3 m to fit as many bays as possible.

Writes "parking" into staff_geometry.json: frame (origin, angle) and one entry per bay with its local rectangle,
the rectangle of the aisle strip in front of it, its world centre and the row id.
Run from the project root (CPython with shapely):  python site_data/staff_housing/plan_parking.py
"""
import json, math, os
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely import affinity
from shapely.prepared import prep

HERE = os.path.dirname(os.path.abspath(__file__))
GEO = os.path.join(HERE, "staff_geometry.json")
BAY_W, BAY_D, AISLE = 2.5, 5.0, 6.0
APRON = 2.0
ROW_ANGLE = 54.5                     # deg, direction of the rows in the world frame (X east, Y north)

G = json.load(open(GEO))
site = Polygon(G["outline"])
free = site.difference(unary_union([Polygon(b["pts"]).buffer(APRON, join_style=2)
                                    for b in G["buildings"].values()])).buffer(0)
c = site.centroid
loc = affinity.rotate(free, -ROW_ANGLE, origin=c)
fr = prep(loc)
umin, vmin, umax, vmax = loc.bounds


def row_bays(v):
    """Bays of a double-loaded module whose lower bay edge is at v (local frame)."""
    out = []
    u = umin
    while u < umax:
        if fr.contains(box(u, v + BAY_D, u + BAY_W, v + BAY_D + AISLE)):
            for side, v0 in (("low", v), ("high", v + BAY_D + AISLE)):
                if fr.contains(box(u, v0, u + BAY_W, v0 + BAY_D)):
                    out.append((side, u, v0))
        u += BAY_W
    return out


bays, rows, v = [], 0, vmin
while v < vmax:
    best = max(((len(row_bays(v + s)), s) for s in (0, 0.5, 1, 1.5, 2, 2.5, 3)), key=lambda t: t[0])
    if best[0] >= 4:
        vv = v + best[1]
        for side, u, v0 in row_bays(vv):
            bays.append({"row": rows, "side": side,
                         "bay": [u, v0, u + BAY_W, v0 + BAY_D],
                         "aisle": [u, vv + BAY_D, u + BAY_W, vv + BAY_D + AISLE]})
        rows += 1
        v = vv + 2 * BAY_D + AISLE
    else:
        v += 1.0
a = math.radians(ROW_ANGLE)
for b in bays:                       # world centre of each bay
    uc, vc = (b["bay"][0] + b["bay"][2]) / 2, (b["bay"][1] + b["bay"][3]) / 2
    du, dv = uc - c.x, vc - c.y
    b["xy"] = [round(c.x + du * math.cos(a) - dv * math.sin(a), 3), round(c.y + du * math.sin(a) + dv * math.cos(a), 3)]
G["parking"] = {"origin": [c.x, c.y], "angle_deg": ROW_ANGLE, "bay_w": BAY_W, "bay_d": BAY_D, "aisle": AISLE,
                "apron": APRON, "capacity": len(bays), "rows": rows, "bays": bays}
json.dump(G, open(GEO, "w"), indent=1)
print("capacity %d bays in %d row modules" % (len(bays), rows))
