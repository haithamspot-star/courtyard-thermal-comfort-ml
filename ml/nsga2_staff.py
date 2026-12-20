"""Two-objective NSGA-II: minimise (f1) surrogate-predicted daytime-mean UTCI and (f2) annual landscape water use W (m3/yr).

Binary tournament on (non-domination rank, crowding distance), SBX (eta 15, p 0.9), polynomial mutation (eta 20, p 1/n per gene),
elitist (mu + lambda) survival by non-dominated sorting and crowding distance; integer genes decoded by rounding down.
Every evaluated design is kept in an archive; the Pareto front is the non-dominated subset of the archive.
Hypervolume reference point: (35 C, 12000 m3/yr).
Writes ml/nsga2/{history,archive,pareto,pareto_for_sim}.csv

Usage: python ml/nsga2_staff.py [pop] [generations] [seed] [n_for_sim]
"""
import json, os, sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))
sys.path.insert(0, os.path.join(ROOT, "ml"))
import staff_courtyard_gen as sg
import train_staff as ts
import water_use as wu

POP = int(sys.argv[1]) if len(sys.argv) > 1 else 100
GENS = int(sys.argv[2]) if len(sys.argv) > 2 else 100
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 2026
NSIM = int(sys.argv[4]) if len(sys.argv) > 4 else 12
REF = (35.0, 12000.0)
ts.FEATSET = "design"
MDIR = os.path.join(ROOT, "ml", "design")
OUT = os.path.join(ROOT, "ml", "nsga2")
V = sg.VARIABLES
NV = len(V)
NAMES = [v[0] for v in V]


def decode(x):
    p = {}
    for (name, lo, hi, kind), u in zip(V, x):
        p[name] = int(min(hi, lo + int(u * (hi - lo + 1)))) if kind == "cat" else round(lo + u * (hi - lo), 3)
    return p


_site = None


def _water(p):
    global _site
    if _site is None:
        _site = sg.load_site()
    return wu.water_use(sg.generate(p, _site))


def nd_sort(F):
    n = len(F)
    dom = [[] for _ in range(n)]
    cnt = np.zeros(n, int)
    for i in range(n):
        for j in range(i + 1, n):
            if (F[i] <= F[j]).all() and (F[i] < F[j]).any():
                dom[i].append(j); cnt[j] += 1
            elif (F[j] <= F[i]).all() and (F[j] < F[i]).any():
                dom[j].append(i); cnt[i] += 1
    fronts, cur = [], [i for i in range(n) if cnt[i] == 0]
    while cur:
        fronts.append(cur)
        nxt = []
        for i in cur:
            for j in dom[i]:
                cnt[j] -= 1
                if cnt[j] == 0:
                    nxt.append(j)
        cur = nxt
    return fronts


def crowding(F):
    n = len(F)
    d = np.zeros(n)
    if n <= 2:
        return np.full(n, np.inf)
    for k in range(F.shape[1]):
        o = np.argsort(F[:, k])
        d[o[0]] = d[o[-1]] = np.inf
        span = F[o[-1], k] - F[o[0], k] or 1.0
        for a in range(1, n - 1):
            d[o[a]] += (F[o[a + 1], k] - F[o[a - 1], k]) / span
    return d


def hypervolume(F):
    pts = F[(F[:, 0] < REF[0]) & (F[:, 1] < REF[1])]
    if not len(pts):
        return 0.0
    pts = pts[np.argsort(pts[:, 0])]
    hv, best2 = 0.0, REF[1]
    for f1, f2 in pts:
        if f2 < best2:
            hv += (REF[0] - f1) * (best2 - f2)
            best2 = f2
    return hv


def sbx(a, b, rng, eta=15.0):
    c1, c2 = a.copy(), b.copy()
    for i in range(NV):
        if rng.random() < 0.5 and abs(a[i] - b[i]) > 1e-12:
            u = rng.random()
            beta = (2 * u) ** (1 / (eta + 1)) if u <= 0.5 else (1 / (2 * (1 - u))) ** (1 / (eta + 1))
            c1[i] = 0.5 * ((1 + beta) * a[i] + (1 - beta) * b[i])
            c2[i] = 0.5 * ((1 - beta) * a[i] + (1 + beta) * b[i])
    return np.clip(c1, 0, 0.999999), np.clip(c2, 0, 0.999999)


def mutate(x, rng, eta=20.0):
    y = x.copy()
    for i in range(NV):
        if rng.random() < 1.0 / NV:
            u = rng.random()
            d = (2 * u) ** (1 / (eta + 1)) - 1 if u < 0.5 else 1 - (2 * (1 - u)) ** (1 / (eta + 1))
            y[i] = np.clip(y[i] + d, 0, 0.999999)
    return y


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    booster = xgb.Booster()
    booster.load_model(os.path.join(MDIR, "xgb_utci_mean.json"))
    meta = json.load(open(os.path.join(MDIR, "xgb_utci_mean_meta.json")))
    rng = np.random.default_rng(SEED)
    ARCH = {}
    pool = Pool(max(1, (os.cpu_count() or 4) - 2))

    def evaluate(X):
        keys, plist = [], []
        for x in X:
            p = decode(x)
            keys.append(tuple(p[n] for n in NAMES)); plist.append(p)
        new = [k for k in dict.fromkeys(keys) if k not in ARCH]
        if new:
            ps = [dict(zip(NAMES, k)) for k in new]
            Xf = ts.features(pd.DataFrame(ps))[meta["features"]]
            f1 = booster.predict(xgb.DMatrix(Xf), iteration_range=(0, meta["best_iteration"] + 1))
            f2 = pool.map(_water, ps, chunksize=4)
            for k, a, b in zip(new, f1, f2):
                ARCH[k] = (float(a), float(b))
        return np.array([ARCH[k] for k in keys])

    P = rng.random((POP, NV)) * 0.999999
    F = evaluate(P)
    hist = []
    for g in range(GENS + 1):
        fr = nd_sort(F)
        rank = np.zeros(len(F), int); cd = np.zeros(len(F))
        for r, f in enumerate(fr):
            rank[f] = r; cd[f] = crowding(F[f])
        hv = hypervolume(F[fr[0]])
        hist.append((g, hv, len(fr[0]), len(ARCH)))
        if g % 10 == 0:
            print("gen %3d  hv %.1f  front %d  evaluated %d" % hist[-1], flush=True)
        if g == GENS:
            break
        kids = []
        def pick():
            i, j = rng.integers(0, POP, 2)
            return P[i] if (rank[i], -cd[i]) < (rank[j], -cd[j]) else P[j]
        while len(kids) < POP:
            a, b = pick(), pick()
            c1, c2 = sbx(a, b, rng) if rng.random() < 0.9 else (a.copy(), b.copy())
            kids += [mutate(c1, rng), mutate(c2, rng)]
        K = np.array(kids[:POP])
        FK = evaluate(K)
        allP, allF = np.vstack([P, K]), np.vstack([F, FK])
        newP, newF = [], []
        for f in nd_sort(allF):
            if len(newP) + len(f) <= POP:
                newP += list(f)
            else:
                c = crowding(allF[f])
                newP += [f[i] for i in np.argsort(-c)[:POP - len(newP)]]
                break
        P, F = allP[newP], allF[newP]
    pool.close()

    pd.DataFrame(hist, columns=["generation", "hypervolume", "front_size", "evaluations"]).to_csv(os.path.join(OUT, "history.csv"), index=False)
    A = pd.DataFrame([dict(zip(NAMES, k), utci_pred=v[0], water_m3=v[1]) for k, v in ARCH.items()])
    A.to_csv(os.path.join(OUT, "archive.csv"), index=False)
    Fa = A[["utci_pred", "water_m3"]].values
    front = A.iloc[nd_sort(Fa)[0]].sort_values("water_m3").reset_index(drop=True)
    front.to_csv(os.path.join(OUT, "pareto.csv"), index=False)
    # NSIM designs evenly spread along the front by normalised arc length (both ends included)
    Z = (front[["utci_pred", "water_m3"]].values - front[["utci_pred", "water_m3"]].values.min(0)) / \
        np.ptp(front[["utci_pred", "water_m3"]].values, axis=0)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(Z, axis=0).T))])
    pick_idx = []
    for t in np.linspace(0, s[-1], NSIM):
        k = int(np.argmin(np.abs(s - t)))
        if k not in pick_idx:
            pick_idx.append(k)
    sim = front.iloc[pick_idx].copy()
    sim.insert(0, "id", [8000 + i for i in range(len(sim))])
    sim.to_csv(os.path.join(OUT, "pareto_for_sim.csv"), index=False)
    print("evaluated %d distinct designs; archive front %d; hv first %.1f last %.1f; wrote %d designs for simulation"
          % (len(ARCH), len(front), hist[0][1], hist[-1][1], len(sim)))
