"""Split per-second UF logs into filtration cycles and compute fouling metrics for each.

A filtration period is a stretch where the UF feed flow is on (uf_inflow_gpm > 5) and the backwash flow
is off (|backwash_flow_gpm| < 1), lasting at least MIN_FILTRATION_S seconds. Backwash happens between
filtration periods.

Membrane resistance follows Darcy's law, R = TMP / (mu * J). TMP is the UF inlet pressure minus the
filtrate-side pressure, mu the viscosity of water at the filtrate temperature, and J the flux. The
membrane area is not in the data, so flux is replaced by the UF feed flow in gpm: resistance is reported
in consistent relative units (Pa / (Pa*s * gpm), scaled by 1e-6), which is enough for every comparison in
this study because the area is fixed.

For each cycle:
    r_start, r_end     resistance at the start and end of filtration (median of a 60 s window, after a
                       settling period at the start)
    within_rise        r_end - r_start (reversible fouling built up during the cycle)
    r_next_start       r_start of the next cycle in the same file
    irreversible_rise  r_next_start - r_start (what backwash did not remove)
    bw_efficiency      (r_end - r_next_start) / (r_end - r_start): share of the cycle's rise removed by
                       the backwash; NaN when the rise is under 5% of r_start (too small to
                       measure reliably)
plus duration, mean flow, temperature, TMP, and feed turbidity and pH where those sensors read valid
values.
"""
import numpy as np
import pandas as pd

MIN_FILTRATION_S = 300
SETTLE_S = 90
WINDOW_S = 60
PSI_TO_PA = 6894.757


def water_viscosity(temp_c):
    """Dynamic viscosity of water in Pa*s (Vogel equation), valid roughly 0-100 C."""
    return 2.414e-5 * 10 ** (247.8 / (np.asarray(temp_c, float) + 273.15 - 140.0))


def _runs(mask):
    """Start and end indices (end exclusive) of consecutive True runs."""
    m = np.concatenate([[False], mask.to_numpy(bool), [False]])
    d = np.diff(m.astype(int))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def _valid(series, lo, hi):
    s = series[(series > lo) & (series < hi)]
    return float(s.median()) if len(s) > 0.5 * len(series) else np.nan


def extract_cycles(df, sample_s=1.0):
    """Cycles from one per-second log (DataFrame from io.read_log)."""
    if df is None or len(df) < MIN_FILTRATION_S:
        return pd.DataFrame()
    filt = (df["uf_inflow_gpm"] > 5) & (df["backwash_flow_gpm"].abs() < 1)
    tmp = df["uf_inlet_psi"] - df["uf_filtrate_psi"]
    mu = water_viscosity(df["filtrate_temp_c"].clip(0, 40))
    r = tmp * PSI_TO_PA / (mu * df["uf_inflow_gpm"]) * 1e-6
    settle, win = max(1, round(SETTLE_S / sample_s)), max(3, round(WINDOW_S / sample_s))
    rows = []
    for a, b in _runs(filt):
        if (b - a) * sample_s < MIN_FILTRATION_S:
            continue
        seg = slice(a + settle, b)
        rs = r.iloc[seg]
        if len(rs) < 2 * win:
            continue
        row = {
            "file": df.attrs.get("file"),
            "t_start": df["time"].iloc[a] if "time" in df else pd.NaT,
            "duration_s": (b - a) * sample_s,
            "flow_gpm": float(df["uf_inflow_gpm"].iloc[seg].median()),
            "temp_c": float(df["filtrate_temp_c"].iloc[seg].median()),
            "tmp_start_psi": float(tmp.iloc[a + settle:a + settle + win].median()),
            "tmp_end_psi": float(tmp.iloc[b - win:b].median()),
            "r_start": float(rs.iloc[:win].median()),
            "r_end": float(rs.iloc[-win:].median()),
            "turbidity_ntu": _valid(df["feed_turbidity_ntu"].iloc[seg], 0, 1000),
            "ph": _valid(df["filtrate_ph"].iloc[seg], 4, 11),
            "i_start": a, "i_end": b,
        }
        rows.append(row)
    cyc = pd.DataFrame(rows)
    if cyc.empty:
        return cyc
    cyc["within_rise"] = cyc["r_end"] - cyc["r_start"]
    cyc["r_next_start"] = cyc["r_start"].shift(-1)
    cyc["irreversible_rise"] = cyc["r_next_start"] - cyc["r_start"]
    rise = cyc["within_rise"]
    cyc["bw_efficiency"] = np.where(rise > 0.05 * cyc["r_start"],
                                    (cyc["r_end"] - cyc["r_next_start"]) / rise, np.nan)
    # backwash between this cycle and the next
    bw = []
    for i in range(len(cyc)):
        if i + 1 < len(cyc):
            s = slice(int(cyc["i_end"].iloc[i]), int(cyc["i_start"].iloc[i + 1]))
            flows = df["backwash_flow_gpm"].iloc[s]
            on = flows.abs() > 5
            bw.append({"bw_duration_s": float(on.sum() * sample_s),
                       "bw_flow_gpm": float(flows[on].abs().median()) if on.any() else np.nan})
        else:
            bw.append({"bw_duration_s": np.nan, "bw_flow_gpm": np.nan})
    cyc = pd.concat([cyc, pd.DataFrame(bw)], axis=1)
    cyc["cycle_in_file"] = np.arange(len(cyc))
    return cyc.drop(columns=["i_start", "i_end"])
