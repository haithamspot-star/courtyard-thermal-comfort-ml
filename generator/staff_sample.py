"""Latin Hypercube sample of the Teaching Staff Housing courtyard variables, then run the generator on every row.

Writes generator/design_samples_staff.csv (inputs + landscape metrics).
Usage: python generator/staff_sample.py [n] [seed]
"""
import csv, os, sys
import numpy as np
from scipy.stats import qmc

sys.path.insert(0, os.path.dirname(__file__))
import staff_courtyard_gen as sg

N = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 2026
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def to_params(u):
    p = {}
    for (name, lo, hi, kind), x in zip(sg.VARIABLES, u):
        if kind in ("int", "cat"):
            p[name] = int(min(hi, lo + int(x * (hi - lo + 1))))
        else:
            p[name] = round(lo + x * (hi - lo), 3)
    return p


if __name__ == "__main__":
    site = sg.load_site()
    U = qmc.LatinHypercube(d=len(sg.VARIABLES), seed=SEED).random(N)
    rows = []
    for k, u in enumerate(U):
        p = to_params(u)
        g = sg.generate(p, site)
        row = {"id": k}
        row.update(p)
        row.update({m: round(v, 4) for m, v in g["metrics"].items()})
        rows.append(row)

    out = os.path.join(ROOT, "generator", "design_samples_staff.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    ok = np.array([r["parking_ok"] for r in rows])
    print("rows", N, "| parking requirement met:", int(ok.sum()), "of", N)
    for m in ("n_trees", "tree_canopy_m2", "grass_m2", "water_m2", "canopy_m2"):
        v = np.array([r[m] for r in rows], float)
        print("%-15s min %.0f  median %.0f  max %.0f" % (m, v.min(), np.median(v), v.max()))
    print("saved", out)
