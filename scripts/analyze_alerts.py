"""When should an operator be warned? Alerts for resistance crossing a threshold 24 hours ahead.

The threshold is illustrative: 4.0 relative units, reached by about 20% of the forward test samples (the
data do not record the plant's actual cleaning trigger, and 4.5 never occurs in the test periods). The
actionable case is a *new crossing*: the level is below the threshold now and above it 24 h later.
Persistence can never predict one, so the question is how well the other forecasts and their intervals do.

For samples currently below the threshold, an alert is raised when the forecast level (current level plus
the predicted change) reaches the threshold, using the point forecast, the trend, or the upper end of the
CQR or ACI interval. Recall, precision and alert rate are computed per sample and per crossing episode
(one segment and calendar day of crossings).

Writes results/alerts.csv and figures/alerts.png.
"""
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD = 4.0
H = 24


def evaluate(alert, event, episode):
    tp = int((alert & event).sum())
    caught = episode[event & alert].nunique()
    return {"alerts": int(alert.sum()), "alert_rate": float(alert.mean()),
            "recall": tp / max(int(event.sum()), 1), "precision": tp / max(int(alert.sum()), 1),
            "episodes": int(episode[event].nunique()), "episodes_caught": int(caught)}


def main():
    p = pd.read_csv(ROOT / "results" / "predictions" / f"forward_h{H}.csv", parse_dates=["t_start"])
    below = p[p["level"] < THRESHOLD].copy()
    event = (below["level_true"] >= THRESHOLD).to_numpy()
    target_day = (below["t_start"] + pd.Timedelta(hours=H)).dt.date.astype(str)
    episode = below["segment"].astype(str) + "_" + target_day
    rules = {
        "point forecast (hgb)": below["level"] + below["pred_hgb"],
        "trend": below["level"] + below["pred_trend"],
        "upper end of CQR interval": below["level"] + below["cqr_hi"],
        "upper end of ACI interval": below["level"] + below["aci_hi"],
    }
    rows = []
    for name, forecast in rules.items():
        r = evaluate((forecast >= THRESHOLD).to_numpy(), event, episode)
        rows.append({"rule": name, "threshold": THRESHOLD, "horizon_h": H, "samples_below": len(below),
                     "crossings": int(event.sum()), **r})
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "results" / "alerts.csv", index=False)
    print(out.round(3).to_string(index=False))

    # trade-off curve: alert when the upper interval end is within `margin` of the threshold
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    for name, col, color in (("CQR upper end", "cqr_hi", "tab:blue"), ("ACI upper end", "aci_hi", "tab:green"),
                             ("point forecast", "pred_hgb", "tab:orange")):
        pts = []
        for margin in np.linspace(-0.4, 0.6, 41):
            alert = (below["level"] + below[col] >= THRESHOLD - margin).to_numpy()
            r = evaluate(alert, event, episode)
            pts.append((r["alert_rate"], r["recall"]))
        pts = np.array(pts)
        ax.plot(pts[:, 0], pts[:, 1], marker=".", ms=3, color=color, label=name)
    for _, r in out.iterrows():
        ax.scatter(r["alert_rate"], r["recall"], s=40, edgecolor="k", zorder=5,
                   color={"point forecast (hgb)": "tab:orange", "trend": "tab:red",
                          "upper end of CQR interval": "tab:blue", "upper end of ACI interval": "tab:green"}[r["rule"]])
    ax.set_xlabel("share of samples (below the threshold now) that raise an alert")
    ax.set_ylabel("share of 24 h crossings warned about")
    ax.set_title(f"Warning 24 h before resistance crosses {THRESHOLD} (forward split)\n"
                 "dots: alert at the threshold itself; lines: alert within a margin of it", fontsize=9)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(ROOT / "figures" / "alerts.png", dpi=120)
    print(f"wrote {ROOT / 'results' / 'alerts.csv'} and {ROOT / 'figures' / 'alerts.png'}")


if __name__ == "__main__":
    main()
