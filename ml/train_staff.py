"""XGBoost surrogate for the Teaching Staff Housing study: design variables -> daytime-mean open-ground UTCI.

70/15/15 train / validation / test split, grid search on validation RMSE, test R2 / RMSE / MAE, exact TreeSHAP
(XGBoost built-in pred_contribs, so the shap package is not needed).
Inputs: the 10 design variables (categoricals one-hot encoded) plus layout descriptors that the generator derives
from them in milliseconds without simulation (tree count, crown area, shade-structure area, ground areas).

Usage: python ml/train_staff.py [target] [featset]     featset: design+layout (default) or design
"""
import itertools, json, os, sys

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))
import staff_courtyard_gen as sg

_argv = sys.argv[1:] if __name__ == "__main__" else []      # other scripts import features() with the defaults
TARGET = _argv[0] if len(_argv) > 0 else "utci_mean"
FEATSET = _argv[1] if len(_argv) > 1 else "design+layout"
SEED = 2026
OUT = os.path.join(ROOT, "ml", FEATSET.replace("+", "_"))
os.makedirs(OUT, exist_ok=True)

NUM = [v[0] for v in sg.VARIABLES if v[3] == "float"]
CATS = {"parking_edge": sg.PARKING_EDGES, "parking_shade": sg.PARKING_SHADES, "tree_layout": sg.TREE_LAYOUTS}
LAYOUT = ["n_trees", "tree_canopy_m2", "canopy_m2", "grass_m2", "water_m2", "paving_m2"]


def features(d):
    """Feature table from a frame holding the design variables (+ generator metrics for design+layout)."""
    X = d[NUM + (LAYOUT if FEATSET == "design+layout" else [])].copy().astype(float)
    for c, names in CATS.items():
        for k, nm in enumerate(names):
            X["%s=%s" % (c, nm)] = (d[c].astype(int) == k).astype(int)
    return X


def split(idx, test_size, seed, strat):
    rng = np.random.default_rng(seed)
    a, b = [], []
    for g in np.unique(strat):
        mem = idx[strat == g]
        mem = mem[rng.permutation(len(mem))]
        k = int(round(len(mem) * test_size))
        b += list(mem[:k]); a += list(mem[k:])
    return np.array(sorted(a)), np.array(sorted(b))


def metrics(yt, yp):
    return {"R2": round(float(1 - np.sum((yt - yp) ** 2) / np.sum((yt - yt.mean()) ** 2)), 4),
            "RMSE": round(float(np.sqrt(np.mean((yt - yp) ** 2))), 4),
            "MAE": round(float(np.mean(np.abs(yt - yp))), 4), "n": int(len(yt))}


class Model(object):
    def __init__(self, booster):
        self.booster, self.best_iteration = booster, booster.best_iteration

    def predict(self, X):
        return self.booster.predict(xgb.DMatrix(X), iteration_range=(0, self.best_iteration + 1))


if __name__ == "__main__":
    des = pd.read_csv(os.path.join(ROOT, "generator", "design_samples_staff.csv"))
    res_ = pd.read_csv(os.path.join(ROOT, "simulation", "results_staff.csv"))
    d = des.merge(res_, on="id").sort_values("id").reset_index(drop=True)
    d.to_csv(os.path.join(ROOT, "simulation", "dataset_staff.csv"), index=False)
    X, y = features(d), d[TARGET].values
    FEATS = list(X.columns)
    strat = (d.parking_shade.astype(str) + "_" + d.tree_layout.astype(str)).values
    idx = np.arange(len(d))
    i_tr, i_tmp = split(idx, 0.30, SEED, strat)
    i_va, i_te = split(i_tmp, 0.50, SEED, strat[i_tmp])
    Xtr, Xva, Xte, ytr, yva, yte = X.iloc[i_tr], X.iloc[i_va], X.iloc[i_te], y[i_tr], y[i_va], y[i_te]
    print("rows", len(d), "| split", len(i_tr), len(i_va), len(i_te), "| features", len(FEATS))
    dtr, dva = xgb.DMatrix(Xtr, label=ytr), xgb.DMatrix(Xva, label=yva)
    grid = {"max_depth": [3, 4, 6], "eta": [0.03, 0.1], "subsample": [0.8], "colsample_bytree": [0.8, 1.0],
            "min_child_weight": [1, 5]}
    best = None
    for vals in itertools.product(*grid.values()):
        p = dict(zip(grid, vals))
        b = xgb.train(dict(p, objective="reg:squarederror", eval_metric="rmse", seed=SEED, nthread=4), dtr,
                      num_boost_round=3000, evals=[(dva, "val")], early_stopping_rounds=100, verbose_eval=False)
        m = Model(b)
        rmse = float(np.sqrt(np.mean((yva - m.predict(Xva)) ** 2)))
        if best is None or rmse < best[0]:
            best = (rmse, p, m)
    val_rmse, params, model = best
    out = {"target": TARGET, "featset": FEATSET, "features": FEATS, "params": params,
           "n_trees": int(model.best_iteration + 1), "train": metrics(ytr, model.predict(Xtr)),
           "validation": metrics(yva, model.predict(Xva)), "test": metrics(yte, model.predict(Xte)),
           "y_range": [float(y.min()), float(y.max())], "y_sd": float(y.std())}
    for c, names in CATS.items():
        for k, nm in enumerate(names):
            s = d[c].values[i_te] == k
            out["test_%s=%s" % (c, nm)] = metrics(yte[s], model.predict(Xte)[s])
    model.booster.save_model(os.path.join(OUT, "xgb_%s.json" % TARGET))
    json.dump({"best_iteration": int(model.best_iteration), "features": FEATS},
              open(os.path.join(OUT, "xgb_%s_meta.json" % TARGET), "w"))
    pd.DataFrame({"id": d.id.values[i_te], "actual": yte, "predicted": model.predict(Xte)}).to_csv(
        os.path.join(OUT, "test_predictions_%s.csv" % TARGET), index=False)

    # exact TreeSHAP on all rows
    contrib = model.booster.predict(xgb.DMatrix(X), pred_contribs=True, iteration_range=(0, model.best_iteration + 1))
    sv = pd.DataFrame(contrib[:, :-1], columns=FEATS)
    sv.assign(id=d.id.values).to_csv(os.path.join(OUT, "shap_values_%s.csv" % TARGET), index=False)
    imp = sv.abs().mean()
    grouped = {}
    for f in FEATS:                                   # one-hot columns of a categorical count as one variable
        g = f.split("=")[0]
        grouped[g] = grouped.get(g, 0.0) + float(imp[f])
    out["shap_mean_abs"] = dict(sorted(((k, round(v, 4)) for k, v in grouped.items()), key=lambda t: -t[1]))
    out["shap_bias"] = float(contrib[0, -1])
    json.dump(out, open(os.path.join(OUT, "results_%s.json" % TARGET), "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("params", "n_trees", "train", "validation", "test", "shap_mean_abs")}, indent=1))
