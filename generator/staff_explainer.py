"""Figures that explain how the 1,200 Teaching Staff Housing designs are generated (before simulation).
Run after staff_sample.py:  python generator/staff_explainer.py
Writes generator/staff_figures/fig1_sampling.png, fig2_build_steps.png, fig3_sample_designs.png
"""
import csv, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import staff_courtyard_gen as sg
import staff_plot as sp

OUT = os.path.join(HERE, "staff_figures")
os.makedirs(OUT, exist_ok=True)
rows = list(csv.DictReader(open(os.path.join(HERE, "design_samples_staff.csv"))))
site = sg.load_site()
OUTLINE = site["outline"]
NUM = [v for v in sg.VARIABLES if v[3] == "float"]
LABEL = {"parking_pos": "Parking position along edge (0-1)", "tree_cover": "Tree canopy cover (share)",
         "tree_radius": "Tree crown radius (m)", "grass_cover": "Grass cover (share)",
         "water_cover": "Water cover (share)", "paving_albedo": "Paving albedo",
         "shade_cover": "Pergola cover (share of paving)"}


def params(r):
    return {n: (int(r[n]) if k == "cat" else float(r[n])) for n, lo, hi, k in sg.VARIABLES}


def outline(ax):
    xs = [p[0] for p in OUTLINE] + [OUTLINE[0][0]]
    ys = [p[1] for p in OUTLINE] + [OUTLINE[0][1]]
    ax.plot(xs, ys, color="#d32f2f", lw=1)


# ---------------------------------------------------------------- figure 1: sampling
fig = plt.figure(figsize=(15, 8.5))
fig.suptitle("Step 1 - Choosing the numbers: Latin Hypercube Sampling (1,200 designs, seed 2026)", fontsize=14, weight="bold")
ax = fig.add_axes([0.04, 0.12, 0.40, 0.72])
rng = np.random.default_rng(1)
pr = rng.random((20, 2))
from scipy.stats import qmc
lh = qmc.LatinHypercube(d=2, seed=3).random(20)
for k, (P, col, lab) in enumerate([(pr, "#999999", "plain random (gaps and clumps)"), (lh, "#1565c0", "Latin Hypercube (one point per row and column)")]):
    ax.scatter(P[:, 0] + (1.1 if k else 0), P[:, 1], s=28, color=col)
    for i in range(1, 20):
        ax.axhline(i / 20, xmin=(0.0 if not k else 0.524), xmax=(0.476 if not k else 1.0), color="#eeeeee", lw=0.5, zorder=0)
        ax.axvline(i / 20 + (1.1 if k else 0), ymin=0.045, ymax=0.955, color="#eeeeee", lw=0.5, zorder=0)
    ax.add_patch(mp.Rectangle((1.1 if k else 0, 0), 1, 1, fill=False, ec="#555555"))
    ax.text((1.1 if k else 0) + 0.5, -0.09, lab, ha="center", fontsize=10)
ax.set_xlim(-0.05, 2.15); ax.set_ylim(-0.15, 1.05); ax.axis("off")
ax.set_title("Example with 2 variables and 20 designs", fontsize=11)

for j, (n, lo, hi, k) in enumerate(NUM):
    a = fig.add_axes([0.50 + (j % 4) * 0.125, 0.52 - (j // 4) * 0.40, 0.105, 0.28])
    v = np.array([float(r[n]) for r in rows])
    a.hist(v, bins=12, range=(lo, hi), color="#1565c0", alpha=0.85)
    a.set_title(LABEL[n], fontsize=8)
    a.tick_params(labelsize=7)
    a.set_yticks([])
cats = [("parking_edge", sg.PARKING_EDGES), ("parking_shade", sg.PARKING_SHADES), ("tree_layout", sg.TREE_LAYOUTS)]
a = fig.add_axes([0.50 + 3 * 0.125, 0.12, 0.105, 0.28]); a.axis("off")
txt = "Choice variables\n(equal shares):\n"
for n, names in cats:
    c = np.bincount([int(r[n]) for r in rows], minlength=len(names))
    txt += "\n" + n + "\n" + "\n".join("  %s: %d" % (nm, cc) for nm, cc in zip(names, c))
a.text(0, 1, txt, va="top", fontsize=7.5, family="monospace")
fig.text(0.50, 0.04, "Each histogram is flat: every part of every range is used about equally across the 1,200 designs.",
         fontsize=10)
fig.savefig(os.path.join(OUT, "fig1_sampling.png"), dpi=130, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------- figure 2: build steps of one design
demo = params(rows[0])
demo.update({"parking_edge": 2, "parking_pos": 0.5, "parking_shade": 0, "tree_cover": 0.3, "tree_radius": 3.5,
             "tree_layout": 1, "grass_cover": 0.3, "water_cover": 0.05, "paving_albedo": 0.45, "shade_cover": 0.15})
g = sg.generate(demo, site)
cells = g["cells"]
steps = [
    ("1  Fixed: site boundary, 9 towers (12 floors) + mosque\n+ 2 m paved apron around each block",
     lambda k: k == "apron", False, False, False),
    ("2  Parking: %d bays (2.5 x 5 m, 6 m aisles) in rows\nbetween the towers, nearest the chosen edge first" % sg.N_PARKING_REQ,
     lambda k: k in ("apron", "parking"), False, False, False),
    ("3  Water and grass: placed where the ground is\nfarthest from the buildings (open centres)",
     lambda k: True, False, False, False),
    ("4  Trees: crown size and number from tree cover;\nlayout rule (here: west faces) + shade trees in parking",
     lambda k: True, True, False, False),
    ("5  Pergolas over paving next to the blocks\n(paths and entrances); paving albedo set",
     lambda k: True, True, True, True),
]
fig, axs = plt.subplots(1, 5, figsize=(24, 6.2))
fig.suptitle("Step 2 - Turning one row of numbers into a design (example: south+east parking, tree shade, 30 % trees, 30 % grass, 5 % water, 15 % pergolas)",
             fontsize=12, weight="bold")
for ax, (title, show, trees, canopy, _) in zip(axs, steps):
    gg = dict(g)
    gg["cells"] = [(x, y, k if show(k) else "none") for x, y, k in cells]
    for x, y, k in gg["cells"]:
        if k != "none":
            ax.add_patch(mp.Rectangle((x - 0.5, y - 0.5), 1, 1, color=sp.COL[k], lw=0))
    if canopy:
        for x, y, k in g["canopies"]:
            ax.add_patch(mp.Rectangle((x - 0.5, y - 0.5), 1, 1, color="#c48a2c", alpha=0.6, lw=0))
    if trees:
        for x, y, r in g["trees"]:
            ax.add_patch(mp.Circle((x, y), r, color="#2e7d32", alpha=0.75, lw=0))
    for b in g["blocks"]:
        ax.add_patch(mp.Polygon(b, closed=True, fc="#9e9e9e", ec="#424242", lw=0.8))
    outline(ax)
    ax.set_aspect("equal"); ax.set_xlim(110, 304); ax.set_ylim(64, 226); ax.axis("off")
    ax.set_title(title, fontsize=9.5, loc="left")
handles = [mp.Patch(color=sp.COL[k], label=k) for k in ("apron", "parking", "water", "grass", "paving")] + \
          [mp.Patch(color="#2e7d32", label="tree crown"), mp.Patch(color="#c48a2c", alpha=0.6, label="pergola")]
fig.legend(handles=handles, loc="lower center", ncol=7, fontsize=10, frameon=False)
m = g["metrics"]
fig.text(0.5, 0.075, "Result: %d parking bays | %d trees (%.0f m2 crowns) | grass %.0f m2 | water %.0f m2 | pergolas %.0f m2"
         % (m["n_bays"], m["n_trees"], m["tree_canopy_m2"], m["grass_m2"], m["water_m2"], m["canopy_m2"]),
         ha="center", fontsize=10)
fig.savefig(os.path.join(OUT, "fig2_build_steps.png"), dpi=110, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------- figure 3: sample of the 1,200
pick = np.random.default_rng(7).choice(len(rows), 24, replace=False)
fig, axs = plt.subplots(4, 6, figsize=(21, 15))
fig.suptitle("Step 3 - 24 of the 1,200 generated designs (same buildings, different ground)", fontsize=15, weight="bold")
for ax, i in zip(axs.ravel(), sorted(pick)):
    r = rows[i]
    gi = sg.generate(params(r), site)
    sp.draw(ax, gi)
    outline(ax)
    ax.set_ylim(64, 226)
    ax.set_title("#%s  park %s/%s  trees %d%% (%s)\ngrass %d%%  water %d%%  pergola %d%%  albedo %.2f" % (
        r["id"], sg.PARKING_EDGES[int(r["parking_edge"])], sg.PARKING_SHADES[int(r["parking_shade"])],
        round(100 * float(r["tree_cover"])), sg.TREE_LAYOUTS[int(r["tree_layout"])],
        round(100 * float(r["grass_cover"])), round(100 * float(r["water_cover"])),
        round(100 * float(r["shade_cover"])), float(r["paving_albedo"])), fontsize=8)
fig.legend(handles=handles[:5] + [handles[5], handles[6], mp.Patch(color="#7a4fb0", alpha=0.55, label="parking canopy")],
           loc="lower center", ncol=8, fontsize=11, frameon=False)
fig.savefig(os.path.join(OUT, "fig3_sample_designs.png"), dpi=90, bbox_inches="tight")
plt.close(fig)
print("saved", OUT)
