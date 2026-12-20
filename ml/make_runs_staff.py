"""Design lists for the extra simulation runs of the paper (run after optimise + re-simulation of the candidates).

1. ml/runs/sweeps.csv   one-variable-at-a-time sweeps around the reference design (mid-range values), full simulation
2. ml/runs/steps.csv    cumulative measures from the existing site to the optimised design (which measure buys what)
3. ml/runs/key.csv      baseline-like designs, reference, best sampled and best optimised (for maps and sensitivity)
Usage: python ml/make_runs_staff.py
"""
import os, sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))
import staff_courtyard_gen as sg

OUT = os.path.join(ROOT, "ml", "runs")
os.makedirs(OUT, exist_ok=True)
V = sg.VARIABLES
NAMES = [v[0] for v in V]
REF = {"parking_edge": 2, "parking_pos": 0.5, "parking_shade": 0, "tree_cover": 0.25, "tree_radius": 3.5,
       "tree_layout": 0, "grass_cover": 0.30, "water_cover": 0.05, "paving_albedo": 0.40, "shade_cover": 0.15}

# ---- 1. sweeps
rows = []
for name, lo, hi, kind in V:
    levels = list(range(int(lo), int(hi) + 1)) if kind == "cat" else [round(lo + (hi - lo) * k / 6.0, 4) for k in range(7)]
    for lv in levels:
        r = dict(REF)
        r[name] = lv
        r.update(id="sw_%s_%s" % (name, lv), var=name, level=lv)
        rows.append(r)
pd.DataFrame(rows)[["id", "var", "level"] + NAMES].to_csv(os.path.join(OUT, "sweeps.csv"), index=False)

# ---- 2 + 3 need the optimised design
cand = os.path.join(ROOT, "ml", "opt", "candidates_sim.csv")
if os.path.exists(cand):
    c = pd.read_csv(os.path.join(ROOT, "ml", "opt", "candidates.csv")).merge(pd.read_csv(cand), on="id")
    best = c.sort_values("utci_mean").iloc[0]
    B = dict((n, best[n]) for n in NAMES)
    bare = {"parking_edge": int(B["parking_edge"]), "parking_pos": float(B["parking_pos"]), "parking_shade": 0,
            "tree_cover": 0.0, "tree_radius": float(B["tree_radius"]), "tree_layout": int(B["tree_layout"]),
            "grass_cover": 0.0, "water_cover": 0.0, "paving_albedo": 0.12, "shade_cover": 0.0}
    steps, cur = [], dict(bare)
    # the generator always shades the parking, so step 0 is 'organised, shaded parking + dark paving, nothing else'
    for label, upd in [("S0 organised parking (shaded), dark paving", {"parking_shade": int(B["parking_shade"])}),
                       ("S1 + paving albedo", {"paving_albedo": float(B["paving_albedo"])}),
                       ("S2 + grass", {"grass_cover": float(B["grass_cover"])}),
                       ("S3 + water", {"water_cover": float(B["water_cover"])}),
                       ("S4 + pergolas", {"shade_cover": float(B["shade_cover"])}),
                       ("S5 + trees (= optimised)", {"tree_cover": float(B["tree_cover"])})]:
        cur.update(upd)
        r = dict(cur)
        r.update(id=label.split(" ")[0], label=label)
        steps.append(r)
    pd.DataFrame(steps)[["id", "label"] + NAMES].to_csv(os.path.join(OUT, "steps.csv"), index=False)

    d = pd.read_csv(os.path.join(ROOT, "simulation", "dataset_staff.csv"))
    key = []
    for tag, row in (("ref", REF), ("best_sampled", d.sort_values("utci_mean").iloc[0]),
                     ("worst_sampled", d.sort_values("utci_mean").iloc[-1]),
                     ("median_sampled", d.sort_values("utci_mean").iloc[len(d) // 2]), ("optimised", B)):
        r = dict((n, row[n]) for n in NAMES)
        r["id"] = tag
        key.append(r)
    pd.DataFrame(key)[["id"] + NAMES].to_csv(os.path.join(OUT, "key.csv"), index=False)
    print("optimised design:", B)
print("written to", OUT)
