import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from uftrust.conformal import aci_intervals, conformal_quantile, coverage, cqr_interval, cqr_scores  # noqa: E402
from uftrust.features import add_segments, build_samples  # noqa: E402


def test_cqr_reaches_target_on_exchangeable_data():
    rng = np.random.default_rng(0)
    y = rng.normal(0, 1, 6000)
    lo, hi = np.full_like(y, -0.5), np.full_like(y, 0.5)  # deliberately too narrow
    q = conformal_quantile(cqr_scores(lo[:3000], hi[:3000], y[:3000]), alpha=0.1)
    a, b = cqr_interval(lo[3000:], hi[3000:], q)
    assert 0.88 <= coverage(a, b, y[3000:]) <= 0.92


def test_aci_recovers_coverage_after_a_shift():
    rng = np.random.default_rng(1)
    n = 4000
    y = np.r_[rng.normal(0, 1, n // 2), rng.normal(0, 3, n // 2)]  # noise triples halfway
    lo, hi = np.full(n, -1.0), np.full(n, 1.0)
    cal = cqr_scores(lo[:500], hi[:500], rng.normal(0, 1, 500))
    t = np.arange(n, dtype=float)
    a, b, _ = aci_intervals(lo, hi, y, t, t + 1, cal, alpha=0.1, gamma=0.01)
    second_half = slice(n // 2 + 500, n)
    static_q = conformal_quantile(cal, 0.1)
    static_cov = coverage(lo[second_half] - static_q, hi[second_half] + static_q, y[second_half])
    assert coverage(a[second_half], b[second_half], y[second_half]) > static_cov + 0.1


def test_segments_split_on_gaps_and_drops():
    t = pd.date_range("2014-01-01", periods=300, freq="10min")
    r = np.r_[np.linspace(3, 4, 150), np.linspace(2, 2.5, 150)]  # a clean halfway
    c = pd.DataFrame({"t_start": t, "r_start": r})
    c = pd.concat([c, pd.DataFrame({"t_start": [t[-1] + pd.Timedelta(hours=12)], "r_start": [2.5]})])
    seg = add_segments(c)["segment"]
    assert seg.nunique() == 3


def test_targets_look_only_ahead_within_a_segment():
    t = pd.date_range("2014-01-01", periods=600, freq="10min")
    c = pd.DataFrame({"t_start": t, "r_start": np.linspace(3, 4, 600)})
    for col in ("temp_c", "flow_gpm", "turbidity_ntu", "within_rise", "bw_duration_s", "duration_s"):
        c[col] = 1.0
    s = build_samples(c, horizons=(6,))
    ok = s.dropna(subset=["target_h6"])
    assert len(ok) > 0 and (ok["target_h6"] > 0).all()  # resistance rises, so the change ahead is positive
    assert s["target_h6"].isna().iloc[-10:].all()      # no target past the end of the data
