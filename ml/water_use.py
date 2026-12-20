"""Annual landscape water use W (m3/yr) of a generated design, Eq. 3 of the paper (landscape coefficient method).
W = 1e-3 * sum_m { [KLg*Agrass/etag + KLt*Atree/etat] * max(0, ET0_m - Pe_m) + Kw*Awater*max(0, ET0_m - P_m) }
Atree = tree crowns not over turf (or ponds). Pure Python + numpy; ET0 and rain from ml/et0_monthly.json.
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "generator"))
import staff_courtyard_gen as sg

KL_GRASS, KL_TREE, K_WATER = 0.6, 0.5, 1.05        # landscape coefficients (Costello & Jones; FAO-56 open water)
ETA_GRASS, ETA_TREE = 0.75, 0.90                   # field application efficiency (sprinkler on turf, drip on trees)
_M = json.load(open(os.path.join(HERE, "et0_monthly.json")))
ET0, RAIN = _M["et0_mm"], _M["rain_mm"]
PE = [max(0.0, 0.6 * p - 10.0) if p < 75.0 else 0.8 * p - 25.0 for p in RAIN]   # FAO effective rain (monthly)


def areas(g):
    """(grass m2, tree-crown m2 not over turf/ponds, water m2) of a generated design."""
    xy = np.array([(c[0], c[1]) for c in g["cells"]], float)
    kind = np.array([c[2] for c in g["cells"]])
    under = np.zeros(len(xy), bool)
    for x, y, r in g["trees"]:
        under |= (xy[:, 0] - x) ** 2 + (xy[:, 1] - y) ** 2 < r * r
    a_grass = float((kind == "grass").sum()) * sg.GRID ** 2
    a_water = float((kind == "water").sum()) * sg.GRID ** 2
    crowns = sum(math.pi * r * r for x, y, r in g["trees"])           # crown area of every tree (analytic)
    over_grass = float((under & (kind == "grass")).sum()) * sg.GRID ** 2     # crowns over turf are watered with the turf
    a_tree = crowns - over_grass
    return a_grass, a_tree, a_water


def water_use(g, kl_grass=KL_GRASS, kl_tree=KL_TREE):
    ag, at, aw = areas(g)
    w = 0.0
    for m in range(12):
        irr = max(0.0, ET0[m] - PE[m])
        w += (kl_grass * ag / ETA_GRASS + kl_tree * at / ETA_TREE) * irr + K_WATER * aw * max(0.0, ET0[m] - RAIN[m])
    return w * 1e-3


if __name__ == "__main__":
    site = sg.load_site()
    p = {"parking_edge": 2, "parking_pos": 0.5, "parking_shade": 0, "tree_cover": 0.3, "tree_radius": 3.5, "tree_layout": 1,
         "grass_cover": 0.3, "water_cover": 0.03, "paving_albedo": 0.45, "shade_cover": 0.15}
    g = sg.generate(p, site)
    print(areas(g), water_use(g), "ET0 year", sum(ET0), "rain", sum(RAIN))
