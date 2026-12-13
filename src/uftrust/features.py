"""Forecasting samples from the cycle table.

Resistance alternates between operating modes from one cycle to the next, so the quantity forecast is
the resistance *level*: the median starting resistance over the past hour of cycles. For a cycle at time
t, the target is the change in level from t to t + h. Every feature uses only cycles at or before t in
the same segment.

Segments. A new segment starts after a gap of more than GAP_H hours with no cycles, or when the level
drops below DROP_FRAC of its maximum over the previous 12 hours (a chemical clean or membrane change).
Forecasts never cross a segment boundary: a clean is a decision the operator makes, not something to
forecast, and the question an operator asks is how resistance will build until the next one.
"""
import numpy as np
import pandas as pd

GAP_H = 6.0
DROP_FRAC = 0.8
LEVEL_WINDOW = "1h"
MIN_AGE_H = 2.0

FEATURES = [
    "level", "level_6h_ago_delta", "level_24h_ago_delta", "slope_6h", "slope_24h", "age_h",
    "temp_c_1h", "temp_change_24h", "flow_gpm_1h", "turbidity_1h", "within_rise_6h",
    "bw_duration_6h", "duration_1h", "hour",
]


def add_segments(c):
    """Sort cycles, add the 1-hour resistance level and a segment id."""
    c = c.sort_values("t_start").reset_index(drop=True).copy()
    gap = c["t_start"].diff().dt.total_seconds().div(3600).fillna(np.inf) > GAP_H
    c["block"] = gap.cumsum()
    idx = c.set_index("t_start")
    c["level"] = idx.groupby("block")["r_start"].transform(
        lambda s: s.rolling(LEVEL_WINDOW).median()).to_numpy()
    # Walk forward: a clean is a drop below DROP_FRAC of the peak level seen in the current segment over
    # the previous 12 hours; the peak resets when a new segment starts.
    t = c["t_start"].to_numpy()
    lvl = c["level"].to_numpy()
    seg = np.zeros(len(c), int)
    s, window, seg_t0 = 0, [], t[0]  # window: (time, level) of the current segment within the last 12 h
    for i in range(len(c)):
        if gap.iloc[i] and i > 0:
            s, window, seg_t0 = s + 1, [], t[i]
        window = [(tt, v) for tt, v in window if t[i] - tt <= np.timedelta64(12, "h")]
        settled = t[i] - seg_t0 >= np.timedelta64(int(MIN_AGE_H * 3600), "s")  # level still mixing after a reset
        if window and settled and lvl[i] < DROP_FRAC * max(v for _, v in window):
            s, window, seg_t0, settled = s + 1, [], t[i], False
        seg[i] = s
        if settled:  # levels from the first hours after a reset still mix in pre-clean cycles
            window.append((t[i], lvl[i]))
    c["segment"] = seg
    c["seg_start"] = c.groupby("segment")["t_start"].transform("min")
    c["age_h"] = (c["t_start"] - c["seg_start"]).dt.total_seconds() / 3600
    return c


def _rolling(c, col, window, how="median"):
    idx = c.set_index("t_start")
    return idx.groupby("segment")[col].transform(
        lambda s: getattr(s.rolling(window, min_periods=1), how)()).to_numpy()


def _value_at(c, offset_h, col="level", tolerance_h=1.0, direction="backward"):
    """Value of `col` at t + offset_h in the same segment (merge_asof), NaN if no cycle is close enough."""
    left = c[["t_start", "segment"]].copy()
    left["key"] = left["t_start"] + pd.to_timedelta(offset_h, unit="h")
    left["_order"] = np.arange(len(left))
    right = c[["t_start", "segment", col]].rename(columns={"t_start": "key", col: "_v"})
    m = pd.merge_asof(left.sort_values("key"), right.sort_values("key"), on="key", by="segment",
                      direction=direction, tolerance=pd.Timedelta(hours=tolerance_h))
    return m.sort_values("_order")["_v"].to_numpy()


def build_samples(cycles, horizons=(6, 24, 72)):
    """One row per cycle with features, plus `target_h{h}` (change in level over h hours) per horizon."""
    c = add_segments(cycles)
    c["temp_c_1h"] = _rolling(c, "temp_c", LEVEL_WINDOW, "mean")
    c["flow_gpm_1h"] = _rolling(c, "flow_gpm", LEVEL_WINDOW)
    c["turbidity_1h"] = _rolling(c, "turbidity_ntu", LEVEL_WINDOW)
    c["within_rise_6h"] = _rolling(c, "within_rise", "6h")
    c["bw_duration_6h"] = _rolling(c, "bw_duration_s", "6h")
    c["duration_1h"] = _rolling(c, "duration_s", LEVEL_WINDOW)
    lvl6, lvl24 = _value_at(c, -6), _value_at(c, -24)
    c["level_6h_ago_delta"] = c["level"] - lvl6
    c["level_24h_ago_delta"] = c["level"] - lvl24
    c["slope_6h"] = c["level_6h_ago_delta"] / 6
    c["slope_24h"] = c["level_24h_ago_delta"] / 24
    c["temp_change_24h"] = c["temp_c_1h"] - _value_at(c, -24, "temp_c_1h")
    c["hour"] = c["t_start"].dt.hour + c["t_start"].dt.minute / 60
    for h in horizons:
        c[f"level_h{h}"] = _value_at(c, h)
        c[f"target_h{h}"] = c[f"level_h{h}"] - c["level"]
    return c[c["age_h"] >= MIN_AGE_H].reset_index(drop=True)
