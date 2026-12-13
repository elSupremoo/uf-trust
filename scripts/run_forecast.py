"""Forecast the resistance level 6, 24 and 72 hours ahead under three evaluation splits, with intervals.

Usage:
    python scripts/run_forecast.py

Splits
    random    80/20 random split of forecast samples (seed 0): neighbouring cycles land on both sides
    authors   the original authors' split by day (training/ vs test/ folders)
    forward   three rolling-origin folds: test on a later period, train only on samples whose target
              time ends at least one day before the test period starts

Models (each predicts the change in level over the horizon)
    persistence   no change
    trend         the last 24 h slope (or 6 h if 24 h is missing) carried forward
    hgb           gradient-boosted trees (scikit-learn HistGradientBoostingRegressor) on the features in
                  uftrust.features.FEATURES
Intervals: 5% and 95% quantile models (hgb), conformalized on a calibration set held out from training
(the most recent 20% for forward folds, a random 20% otherwise); for the forward split also adaptive
conformal inference (ACI) over the test stream, updated only as outcomes become known.

Writes results/forecast_summary.csv, results/predictions/<split>_h<h>.csv and results/config.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uftrust import conformal  # noqa: E402
from uftrust.features import FEATURES, build_samples  # noqa: E402

HORIZONS = (6, 24, 72)
ALPHA = 0.1
SEED = 0
FORWARD_FOLDS = [("2014-03-01", "2014-06-01"), ("2014-06-01", "2014-10-01"), ("2015-01-01", "2015-04-15")]
HGB = dict(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0,
           random_state=SEED)
RES = ROOT / "results"


def fit_predict(train, cal, test, h):
    y_tr = train[f"target_h{h}"].to_numpy()
    X_tr, X_cal, X_te = train[FEATURES], cal[FEATURES], test[FEATURES]
    point = HistGradientBoostingRegressor(loss="absolute_error", **HGB).fit(X_tr, y_tr)
    lo_m = HistGradientBoostingRegressor(loss="quantile", quantile=ALPHA / 2, **HGB).fit(X_tr, y_tr)
    hi_m = HistGradientBoostingRegressor(loss="quantile", quantile=1 - ALPHA / 2, **HGB).fit(X_tr, y_tr)
    out = test[["t_start", "segment", "authors_split", "level", f"level_h{h}", f"target_h{h}",
                "slope_6h", "slope_24h"]].copy()
    out = out.rename(columns={f"target_h{h}": "y", f"level_h{h}": "level_true"})
    out["pred_persistence"] = 0.0
    slope = test["slope_24h"].fillna(test["slope_6h"]).fillna(0.0).to_numpy()
    out["pred_trend"] = slope * h
    out["pred_hgb"] = point.predict(X_te)
    lo, hi = lo_m.predict(X_te), hi_m.predict(X_te)
    out["q_lo"], out["q_hi"] = lo, hi
    cal_scores = conformal.cqr_scores(lo_m.predict(X_cal), hi_m.predict(X_cal), cal[f"target_h{h}"].to_numpy())
    q = conformal.conformal_quantile(cal_scores, ALPHA)
    out["cqr_lo"], out["cqr_hi"] = conformal.cqr_interval(lo, hi, q)
    out["cqr_q"] = q
    return out, cal_scores


def metrics(df, split, h, fold="all"):
    rows = []
    base = np.mean(np.abs(df["y"]))
    for m in ("persistence", "trend", "hgb"):
        err = df[f"pred_{m}"] - df["y"]
        rows.append({"split": split, "horizon_h": h, "fold": fold, "model": m, "n": len(df),
                     "mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err ** 2))),
                     "skill_vs_persistence": float(1 - np.mean(np.abs(err)) / base)})
    for name in ("cqr", "aci") if "aci_lo" in df else ("cqr",):
        lo, hi = df[f"{name}_lo"], df[f"{name}_hi"]
        row = {"split": split, "horizon_h": h, "fold": fold, "model": f"interval_{name}", "n": len(df),
               "coverage": conformal.coverage(lo, hi, df["y"]), "mean_width": float(np.mean(hi - lo)),
               "median_width": float(np.median(hi - lo))}
        if name == "aci":
            row["share_capped"] = float(np.mean(df["aci_alpha"] < 1.0 / (len(df) + 1)))
        rows.append(row)
    return rows


def main():
    cycles = pd.read_csv(ROOT / "data" / "processed" / "cycles.csv", parse_dates=["t_start"])
    s = build_samples(cycles, HORIZONS)
    (RES / "predictions").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    summary = []
    for h in HORIZONS:
        d = s.dropna(subset=[f"target_h{h}"]).reset_index(drop=True)

        # random split
        is_test = rng.random(len(d)) < 0.2
        train_all, test = d[~is_test], d[is_test]
        cal_mask = rng.random(len(train_all)) < 0.2
        out, _ = fit_predict(train_all[~cal_mask], train_all[cal_mask], test, h)
        out.to_csv(RES / "predictions" / f"random_h{h}.csv", index=False)
        summary += metrics(out, "random", h)

        # authors' split by day
        train_all, test = d[d["authors_split"] == "training"], d[d["authors_split"] == "test"]
        cal_mask = rng.random(len(train_all)) < 0.2
        out, _ = fit_predict(train_all[~cal_mask], train_all[cal_mask], test, h)
        out.to_csv(RES / "predictions" / f"authors_h{h}.csv", index=False)
        summary += metrics(out, "authors", h)

        # forward-in-time, rolling origin
        folds = []
        for k, (a, b) in enumerate(FORWARD_FOLDS):
            a, b = pd.Timestamp(a), pd.Timestamp(b)
            cutoff = a - pd.Timedelta(days=1)
            train_all = d[d["t_start"] + pd.Timedelta(hours=h) < cutoff].sort_values("t_start")
            test = d[(d["t_start"] >= a) & (d["t_start"] < b)]
            if len(test) == 0 or len(train_all) < 200:
                continue
            n_cal = int(0.2 * len(train_all))
            out, cal_scores = fit_predict(train_all.iloc[:-n_cal], train_all.iloc[-n_cal:], test, h)
            t_made = out["t_start"].to_numpy()
            t_rev = (out["t_start"] + pd.Timedelta(hours=h)).to_numpy()
            out["aci_lo"], out["aci_hi"], out["aci_alpha"] = conformal.aci_intervals(
                out["q_lo"], out["q_hi"], out["y"], t_made, t_rev, cal_scores, alpha=ALPHA, gamma=0.005)
            out["fold"] = k
            summary += metrics(out, "forward", h, fold=k)
            folds.append(out)
        fwd = pd.concat(folds, ignore_index=True)
        fwd.to_csv(RES / "predictions" / f"forward_h{h}.csv", index=False)
        summary += metrics(fwd, "forward", h)
        print(f"h={h}: samples {len(d)}")

    summ = pd.DataFrame(summary)
    summ.to_csv(RES / "forecast_summary.csv", index=False)
    (RES / "config.json").write_text(json.dumps({"horizons_h": HORIZONS, "alpha": ALPHA, "seed": SEED,
                                                 "forward_folds": FORWARD_FOLDS, "hgb": HGB,
                                                 "features": FEATURES}, indent=2))
    show = summ[summ["fold"] == "all"]
    pts = show[show["model"].isin(["persistence", "trend", "hgb"])].pivot_table(
        index=["horizon_h", "split"], columns="model", values="mae").round(4)
    print("\nMAE of the change in resistance level (relative units)\n", pts.to_string())
    iv = show[show["model"].str.startswith("interval")].pivot_table(
        index=["horizon_h", "split"], columns="model", values=["coverage", "mean_width"]).round(3)
    print("\nIntervals (90% target)\n", iv.to_string())


if __name__ == "__main__":
    main()
