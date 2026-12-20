"""Single-objective genetic optimisation of the courtyard design for thermal comfort, driven by the surrogate.

Objective: minimise the predicted daytime-mean open-ground UTCI (15 July, 08-18 h).
Real-coded GA: binary tournament, simulated binary crossover (eta 15, p 0.9), polynomial mutation (eta 20, p 1/n),
elitist (mu + lambda) replacement. Categorical genes are decoded by rounding down.
Writes ml/opt/candidates.csv (the N best distinct designs, ids from 9000) for re-simulation with sim_staff.py,
and ml/opt/history.csv (best and mean predicted UTCI per generation).

Usage: python ml/optimise_staff.py [pop] [generations] [seed] [n_candidates]
"""
import csv, json, os, sys

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))
sys.path.insert(0, os.path.join(ROOT, "ml"))
import staff_courtyard_gen as sg
import train_staff as ts

POP = int(sys.argv[1]) if len(sys.argv) > 1 else 80
GENS = int(sys.argv[2]) if len(sys.argv) > 2 else 60
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 2026
NCAND = int(sys.argv[4]) if len(sys.argv) > 4 else 40
TARGET = "utci_mean"
ts.FEATSET = "design"                 # the surrogate with the 10 design variables only (as accurate as with layout)
MDIR = os.path.join(ROOT, "ml", "design")
OUT = os.path.join(ROOT, "ml", "opt")
os.makedirs(OUT, exist_ok=True)

booster = xgb.Booster()
booster.load_model(os.path.join(MDIR, "xgb_%s.json" % TARGET))
meta = json.load(open(os.path.join(MDIR, "xgb_%s_meta.json" % TARGET)))
site = sg.load_site()
V = sg.VARIABLES
n = len(V)
rng = np.random.default_rng(SEED)
CACHE = {}


def decode(x):
    p = {}
    for (name, lo, hi, kind), u in zip(V, x):
        p[name] = int(min(hi, lo + int(u * (hi - lo + 1)))) if kind == "cat" else round(lo + u * (hi - lo), 3)
    return p


def evaluate(x):
    p = decode(x)
    key = tuple(p[v[0]] for v in V)
    if key not in CACHE:
        X = ts.features(pd.DataFrame([p]))[meta["features"]]
        CACHE[key] = (float(booster.predict(xgb.DMatrix(X), iteration_range=(0, meta["best_iteration"] + 1))[0]), p)
    return CACHE[key][0]


def sbx(a, b, eta=15.0):
    c1, c2 = a.copy(), b.copy()
    for i in range(n):
        if rng.random() < 0.5 and abs(a[i] - b[i]) > 1e-12:
            u = rng.random()
            beta = (2 * u) ** (1 / (eta + 1)) if u <= 0.5 else (1 / (2 * (1 - u))) ** (1 / (eta + 1))
            c1[i] = 0.5 * ((1 + beta) * a[i] + (1 - beta) * b[i])
            c2[i] = 0.5 * ((1 - beta) * a[i] + (1 + beta) * b[i])
    return np.clip(c1, 0, 0.999999), np.clip(c2, 0, 0.999999)


def mutate(x, eta=20.0):
    y = x.copy()
    for i in range(n):
        if rng.random() < 1.0 / n:
            u = rng.random()
            d = (2 * u) ** (1 / (eta + 1)) - 1 if u < 0.5 else 1 - (2 * (1 - u)) ** (1 / (eta + 1))
            y[i] = np.clip(y[i] + d, 0, 0.999999)
    return y


P = rng.random((POP, n)) * 0.999999
F = np.array([evaluate(x) for x in P])
hist = []
for g in range(GENS):
    kids = []
    while len(kids) < POP:
        i, j = rng.integers(0, POP, 2), rng.integers(0, POP, 2)
        a = P[i[0]] if F[i[0]] < F[i[1]] else P[i[1]]
        b = P[j[0]] if F[j[0]] < F[j[1]] else P[j[1]]
        c1, c2 = sbx(a, b) if rng.random() < 0.9 else (a.copy(), b.copy())
        kids += [mutate(c1), mutate(c2)]
    K = np.array(kids[:POP])
    FK = np.array([evaluate(x) for x in K])
    allP, allF = np.vstack([P, K]), np.concatenate([F, FK])
    order = np.argsort(allF)[:POP]
    P, F = allP[order], allF[order]
    hist.append((g + 1, float(F.min()), float(F.mean()), len(CACHE)))
    if (g + 1) % 10 == 0:
        print("gen %3d  best %.3f  mean %.3f  evaluated %d" % hist[-1], flush=True)

pd.DataFrame(hist, columns=["generation", "best", "mean", "evaluations"]).to_csv(os.path.join(OUT, "history.csv"), index=False)
ranked = sorted(CACHE.values(), key=lambda t: t[0])
rows = []
for k, (f, row) in enumerate(ranked[:NCAND]):
    r = {"id": 9000 + k}
    r.update(row)
    r.update(sg.generate(row, site)["metrics"])      # layout descriptors of the candidate, for the record
    r["utci_pred"] = round(f, 4)
    rows.append(r)
pd.DataFrame(rows).to_csv(os.path.join(OUT, "candidates.csv"), index=False)
print("evaluated %d designs; best predicted %.3f; wrote %d candidates" % (len(CACHE), ranked[0][0], len(rows)))
print({k: rows[0][k] for k in [v[0] for v in V]})
