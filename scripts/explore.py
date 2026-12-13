"""Overview figures of the cycle table (figures/overview.png, figures/example_day.png).

Usage:
    python scripts/explore.py
"""
import sys
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

FIG = ROOT / "figures"


def main():
    c = pd.read_csv(ROOT / "data" / "processed" / "cycles.csv", parse_dates=["t_start"])
    FIG.mkdir(exist_ok=True)
    c["rise_per_h"] = c["within_rise"] / (c["duration_s"] / 3600)

    fig, ax = plt.subplots(4, 1, figsize=(13, 12), sharex=True)
    for split, color in (("training", "tab:blue"), ("test", "tab:orange")):
        s = c[c["authors_split"] == split]
        ax[0].scatter(s["t_start"], s["r_start"], s=2, alpha=0.4, color=color, label=f"authors' {split} days")
        ax[1].scatter(s["t_start"], s["rise_per_h"].clip(-2, 4), s=2, alpha=0.4, color=color)
    ax[0].set_ylabel("resistance at cycle start\n(relative units)")
    ax[0].legend(markerscale=6, fontsize=8)
    ax[1].set_ylabel("rise within cycle\n(per hour, clipped)")
    ax[2].scatter(c["t_start"], c["temp_c"], s=2, alpha=0.4, color="tab:green")
    ax[2].set_ylabel("filtrate temperature (C)")
    ax[3].scatter(c["t_start"], c["turbidity_ntu"], s=2, alpha=0.4, color="tab:brown")
    ax[3].set_yscale("log")
    ax[3].set_ylabel("feed turbidity (NTU, log)\nwhere the sensor was valid")
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle(f"{len(c):,} UF filtration cycles, Port Hueneme, "
                 f"{c['t_start'].min():%b %Y} to {c['t_start'].max():%b %Y}", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG / "overview.png", dpi=110)
    plt.close(fig)

    day = c.groupby(c["t_start"].dt.date).size().idxmax()
    d = c[c["t_start"].dt.date == day]
    fig, ax = plt.subplots(figsize=(11, 4))
    for _, r in d.iterrows():
        t0 = r["t_start"]
        t1 = t0 + pd.to_timedelta(r["duration_s"], unit="s")
        ax.plot([t0, t1], [r["r_start"], r["r_end"]], color="tab:blue", lw=1.5)
    ax.set_ylabel("resistance (relative units)")
    ax.set_title(f"Every filtration cycle on {day} ({len(d)} cycles), from start to end of filtration", fontsize=10)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "example_day.png", dpi=110)
    print(f"wrote {FIG / 'overview.png'} and {FIG / 'example_day.png'}")


if __name__ == "__main__":
    main()
