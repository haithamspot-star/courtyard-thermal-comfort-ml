# -*- coding: utf-8 -*-
"""Courtyard landscape + parking generator for the Teaching Staff Housing site (Smouha).

The nine 12-floor blocks are FIXED (traced from the satellite photo). Only the open ground
changes: shaded surface parking, trees, grass, water, paving material and shade structures.

Pure Python (runs in CPython 3 and Rhino/Grasshopper IronPython 2.7).
Coordinates are metres in the picture frame of site_data/staff_housing/staff_geometry.json
(lower-left corner of the satellite photo = 0,0; X = east, Y = north).

The open ground is a 1 m grid of cells. Every cell gets a ground kind
(apron, parking, water, grass, paving) and may sit under an overhead canopy
(parking canopy or pergola). Trees are separate circles (x, y, r).
"""
from __future__ import division
import json
import math
import os

FLOORS = 12
FLOOR_HEIGHT = 3.2       # m
GRID = 1.0               # m, cell size (same as the UTCI receptor grid)
APRON = 2.0              # m, fixed paved strip around every block (entrances, maintenance)
APARTMENTS = 9 * FLOORS * 2   # 9 towers x 12 floors x 2 apartments per floor
N_PARKING_REQ = APARTMENTS + 10   # Egyptian code: 1 space per apartment; + 10 for the mosque = 226
PARK_TREE_R = 3.0        # m, tree radius used in tree-shaded parking
BAYS_PER_TREE = 3
CANOPY_H = 3.0           # m, parking canopy and pergola height
TREE_MIN_GAP = 1.0       # m, clear gap between tree crowns

PARKING_EDGES = ("south", "east", "south+east")
PARKING_SHADES = ("trees", "canopy")
TREE_LAYOUTS = ("even", "west_faces", "open_centres")

# name, low, high, kind
VARIABLES = [
    ("parking_edge", 0, 2, "cat"),        # index into PARKING_EDGES
    ("parking_pos", 0.0, 1.0, "float"),   # which end of the partly used row keeps its bays (0 = south-west, 1 = north-east)
    ("parking_shade", 0, 1, "cat"),       # index into PARKING_SHADES
    ("tree_cover", 0.0, 0.50, "float"),   # share of landscape ground under tree crowns
    ("tree_radius", 2.0, 5.0, "float"),   # m
    ("tree_layout", 0, 2, "cat"),         # index into TREE_LAYOUTS
    ("grass_cover", 0.0, 0.60, "float"),  # share of landscape ground
    ("water_cover", 0.0, 0.10, "float"),  # share of landscape ground
    ("paving_albedo", 0.10, 0.70, "float"),
    ("shade_cover", 0.0, 0.30, "float"),  # share of remaining paving under pergolas
]

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE_JSON = os.path.join(ROOT, "site_data", "staff_housing", "staff_geometry.json")


# ---------------------------------------------------------------- geometry helpers
def point_in_poly(pt, P):
    x, y = pt
    inside = False
    j = len(P) - 1
    for i in range(len(P)):
        xi, yi = P[i]
        xj, yj = P[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def seg_dist(pt, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((pt[0] - ax) * dx + (pt[1] - ay) * dy) / L))
    return math.hypot(pt[0] - ax - t * dx, pt[1] - ay - t * dy)


def poly_dist(pt, P):
    return min(seg_dist(pt, P[i - 1], P[i]) for i in range(len(P)))


def poly_area(P):
    return abs(sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P)))) / 2.0


def load_site(path=SITE_JSON):
    g = json.load(open(path))
    return {"outline": [tuple(p) for p in g["outline"]],
            "blocks": [[tuple(p) for p in g["bases"][k]] for k in sorted(g["bases"])],
            "names": sorted(g["bases"]),
            "parking": g["parking"]}      # candidate bays from site_data/staff_housing/plan_parking.py


def site_edges(outline):
    """Split the outline into south- and east-facing edges (outward normal direction)."""
    cx = sum(p[0] for p in outline) / len(outline)
    cy = sum(p[1] for p in outline) / len(outline)
    south, east = [], []
    for i in range(len(outline)):
        a, b = outline[i - 1], outline[i]
        nx, ny = b[1] - a[1], -(b[0] - a[0])            # a normal of the segment
        mx, my = (a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cy
        if nx * mx + ny * my < 0:                         # make it point outwards
            nx, ny = -nx, -ny
        L = math.hypot(nx, ny) or 1.0
        nx, ny = nx / L, ny / L
        if ny < -0.7:
            south.append((a, b))
        elif nx > 0.7:
            east.append((a, b))
    return {"south": south, "east": east}


# ---------------------------------------------------------------- fixed site grid
_CACHE = {}


def base_grid(site):
    """Open-ground cells (centres) with distances used by every scenario. Cached per site."""
    key = id(site)
    if key in _CACHE:
        return _CACHE[key]
    out, blocks = site["outline"], site["blocks"]
    edges = site_edges(out)
    xs, ys = [p[0] for p in out], [p[1] for p in out]
    cells = []
    x = math.floor(min(xs)) + GRID / 2
    while x < max(xs):
        y = math.floor(min(ys)) + GRID / 2
        while y < max(ys):
            pt = (x, y)
            if point_in_poly(pt, out) and not any(point_in_poly(pt, b) for b in blocks):
                d_bld = min(poly_dist(pt, b) for b in blocks)
                c = {"x": x, "y": y, "d_bld": d_bld,
                     "d_south": min([seg_dist(pt, a, b) for a, b in edges["south"]] or [1e9]),
                     "d_east": min([seg_dist(pt, a, b) for a, b in edges["east"]] or [1e9]),
                     "s_south": _chain_pos(pt, edges["south"], 0),
                     "s_east": _chain_pos(pt, edges["east"], 1),
                     # west-face score: close to the west / south-west side of a block (afternoon sun side)
                     "west": min(_west_score(pt, b) for b in blocks)}
                cells.append(c)
            y += GRID
        x += GRID
    # which cells each candidate bay and its aisle strip cover (in the rotated parking frame)
    pk = site["parking"]
    a = math.radians(pk["angle_deg"])
    ox, oy = pk["origin"]
    loc = [((c["x"] - ox) * math.cos(a) + (c["y"] - oy) * math.sin(a) + ox,
            -(c["x"] - ox) * math.sin(a) + (c["y"] - oy) * math.cos(a) + oy) for c in cells]
    inside = lambda r: [i for i, (u, v) in enumerate(loc) if r[0] <= u < r[2] and r[1] <= v < r[3]]
    for b in pk["bays"]:
        b["cells"], b["aisle_cells"] = inside(b["bay"]), inside(b["aisle"])
    _CACHE[key] = cells
    return cells


def _chain_pos(pt, segs, axis):
    """Position (0-1) of the point along an edge chain, measured on X (south edge) or Y (east edge)."""
    if not segs:
        return 0.0
    vals = [q[axis] for a, b in segs for q in (a, b)]
    lo, hi = min(vals), max(vals)
    return max(0.0, min(1.0, (pt[axis] - lo) / ((hi - lo) or 1.0)))


def _west_score(pt, P):
    """Distance to the block, doubled when the point is not on its west/south-west side."""
    cx = sum(p[0] for p in P) / len(P)
    cy = sum(p[1] for p in P) / len(P)
    d = poly_dist(pt, P)
    vx, vy = pt[0] - cx, pt[1] - cy
    ang = math.degrees(math.atan2(vy, vx)) % 360      # 180 = west, 225 = south-west
    return d if 150 <= ang <= 260 else 2.0 * d + 10.0


# ---------------------------------------------------------------- scenario
def generate(p, site=None):
    """p: dict of the VARIABLES. Returns cells, trees, canopies and metrics."""
    site = site or load_site()
    cells = base_grid(site)
    edge = PARKING_EDGES[int(p["parking_edge"])]
    shade = PARKING_SHADES[int(p["parking_shade"])]
    layout = TREE_LAYOUTS[int(p["tree_layout"])]

    kind = {}
    for i, c in enumerate(cells):
        if c["d_bld"] <= APRON:
            kind[i] = "apron"

    # 1. parking: 226 bays (2.5 x 5 m, 6 m aisles) chosen from the candidate rows. Rows closest to the chosen
    #    edge(s) fill first; in the one row that is only partly needed, parking_pos decides which end keeps its bays.
    sides = ["south", "east"] if edge == "south+east" else [edge]
    edges = site_edges(site["outline"])
    pk = site["parking"]["bays"]
    row_d = {}
    for b in pk:
        d = min(min(seg_dist(b["xy"], a_, b_) for a_, b_ in edges[s]) for s in sides)
        row_d[b["row"]] = min(row_d.get(b["row"], 1e9), d)
    us = [b["bay"][0] for b in pk]
    u0, u1 = min(us), max(us)
    order = sorted(range(len(pk)), key=lambda j: (row_d[pk[j]["row"]], abs((pk[j]["bay"][0] - u0) / ((u1 - u0) or 1)
                                                                          - p["parking_pos"])))
    chosen = [pk[j] for j in order[:N_PARKING_REQ]]
    park, bay_cells = set(), set()
    for b in chosen:
        for i in b["cells"]:
            bay_cells.add(i)
        park.update(b["cells"])
        park.update(b["aisle_cells"])
    for i in park:
        if i not in kind:
            kind[i] = "parking"
    park = sorted(i for i in park if kind[i] == "parking")
    n_bays = len(chosen)

    # 2. landscape ground = everything not apron / parking
    land = [i for i in range(len(cells)) if i not in kind]
    # open-centre rank: far from buildings first (courtyard centres)
    by_open = sorted(land, key=lambda i: -cells[i]["d_bld"])
    n_water = int(round(p["water_cover"] * len(land)))
    n_grass = int(round(p["grass_cover"] * len(land)))
    for i in by_open[:n_water]:
        kind[i] = "water"
    for i in by_open[n_water:n_water + n_grass]:
        kind[i] = "grass"
    for i in land:
        kind.setdefault(i, "paving")

    # 3. trees on landscape ground (greedy, no crown overlap, never in water)
    r = p["tree_radius"]
    n_trees = int(round(p["tree_cover"] * len(land) * GRID * GRID / (math.pi * r * r)))
    tree_ok = [i for i in land if kind[i] != "water" and cells[i]["d_bld"] >= r]
    if layout == "west_faces":
        order = sorted(tree_ok, key=lambda i: cells[i]["west"])
    elif layout == "open_centres":
        order = sorted(tree_ok, key=lambda i: -cells[i]["d_bld"])
    else:
        order = _even_order(cells, tree_ok, r)
    trees = _place(cells, order, n_trees, r, [])

    # 4. parking shade
    canopies = []
    if shade == "trees":
        # one tree per 3 bays, planted at the back of the bays between neighbouring stalls (crowns over the cars)
        by_row = {}
        for b in chosen:
            by_row.setdefault((b["row"], b["side"]), []).append(b)
        for rb in by_row.values():
            rb.sort(key=lambda b: b["bay"][0])
            for b in rb[BAYS_PER_TREE - 1::BAYS_PER_TREE]:
                trees.append((b["xy"][0], b["xy"][1], PARK_TREE_R))
    else:
        for i in sorted(bay_cells):  # PV / shade canopy over every bay (not the aisles)
            canopies.append((cells[i]["x"], cells[i]["y"], "parking"))

    # 5. pergolas over paving next to the blocks (entrances / walkways)
    pav = sorted((i for i in land if kind[i] == "paving"), key=lambda i: cells[i]["d_bld"])
    for i in pav[:int(round(p["shade_cover"] * len(pav)))]:
        canopies.append((cells[i]["x"], cells[i]["y"], "pergola"))

    site_area = poly_area(site["outline"])
    fp = sum(poly_area(b) for b in site["blocks"])
    count = lambda k: sum(1 for v in kind.values() if v == k) * GRID * GRID
    return {
        "cells": [(c["x"], c["y"], kind[i]) for i, c in enumerate(cells)],
        "trees": trees,
        "canopies": canopies,
        "blocks": site["blocks"],
        "height": FLOORS * FLOOR_HEIGHT,
        "params": dict(p),
        "metrics": {
            "n_bays": n_bays,
            "parking_ok": int(n_bays >= N_PARKING_REQ),
            "parking_capacity": len(pk),
            "open_m2": len(cells) * GRID * GRID,
            "parking_m2": count("parking"),
            "grass_m2": count("grass"),
            "water_m2": count("water"),
            "paving_m2": count("paving") + count("apron"),
            "n_trees": len(trees),
            "tree_canopy_m2": sum(math.pi * t[2] ** 2 for t in trees),
            "canopy_m2": len(canopies) * GRID * GRID,
            "site_coverage": fp / site_area,
            "far": fp * FLOORS / site_area,
        },
    }


def _even_order(cells, idx, r):
    """Cells on a regular lattice of spacing 2r + gap first, then the rest (for even spreading)."""
    s = 2 * r + TREE_MIN_GAP
    on = [i for i in idx if (cells[i]["x"] // s + cells[i]["y"] // s) % 2 == 0 and
          abs(cells[i]["x"] % s - s / 2) < GRID and abs(cells[i]["y"] % s - s / 2) < GRID]
    on_set = set(on)
    return on + [i for i in idx if i not in on_set]


def _place(cells, order, n, r, existing):
    out = []
    for i in order:
        if len(out) >= n:
            break
        x, y = cells[i]["x"], cells[i]["y"]
        if all(math.hypot(x - tx, y - ty) >= r + tr + TREE_MIN_GAP for tx, ty, tr in existing + out):
            out.append((x, y, r))
    return out


if __name__ == "__main__":
    demo = {"parking_edge": 2, "parking_pos": 0.5, "parking_shade": 0, "tree_cover": 0.3, "tree_radius": 3.5, "tree_layout": 1,
            "grass_cover": 0.3, "water_cover": 0.03, "paving_albedo": 0.45, "shade_cover": 0.15}
    g = generate(demo)
    for k, v in sorted(g["metrics"].items()):
        print("%-16s %s" % (k, round(v, 3) if isinstance(v, float) else v))
