import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from uftrust.cycles import extract_cycles, water_viscosity  # noqa: E402
from uftrust.io import TAGS  # noqa: E402


def synthetic_log(n_cycles=4, filt_s=900, bw_s=120, rise=0.5, recovery=0.8):
    """Per-second log with filtration at 20 gpm whose TMP rises linearly, then a backwash that removes
    `recovery` of the rise."""
    rows, tmp0 = [], 5.0
    t = 0
    for _ in range(n_cycles):
        for s in range(filt_s):
            rows.append((t, 20.0, 0.0, 30.0 + tmp0 + rise * s / filt_s, 30.0))
            t += 1
        tmp0 = tmp0 + rise * (1 - recovery)
        for s in range(bw_s):
            rows.append((t, 0.0, 35.0, 31.0, 30.0))
            t += 1
    df = pd.DataFrame(rows, columns=["sec", "uf_inflow_gpm", "backwash_flow_gpm", "uf_inlet_psi", "uf_filtrate_psi"])
    df["filtrate_temp_c"] = 20.0
    df["feed_turbidity_ntu"] = -2.5
    df["filtrate_ph"] = 7.5
    df["time"] = pd.Timestamp("2013-01-01") + pd.to_timedelta(df["sec"], unit="s")
    df.attrs["file"] = "synthetic.csv"
    return df


def test_viscosity_at_20c():
    assert water_viscosity(20.0) == pytest.approx(1.002e-3, rel=0.01)


def test_finds_every_cycle():
    cyc = extract_cycles(synthetic_log(n_cycles=4))
    assert len(cyc) == 4
    assert (cyc["duration_s"] == 900).all()


def test_resistance_rises_within_cycle_and_backwash_recovers_most():
    cyc = extract_cycles(synthetic_log(rise=0.5, recovery=0.8))
    assert (cyc["within_rise"] > 0).all()
    eff = cyc["bw_efficiency"].dropna()
    assert len(eff) == 3
    # the measured rise excludes the settling period, so efficiency is close to, not exactly, 0.8
    assert eff.between(0.6, 1.0).all()
    assert (cyc["irreversible_rise"].dropna() > 0).all()


def test_disconnected_turbidity_reads_as_missing():
    cyc = extract_cycles(synthetic_log())
    assert cyc["turbidity_ntu"].isna().all()
    assert cyc["ph"].notna().all()


def test_short_logs_give_no_cycles():
    assert extract_cycles(synthetic_log(n_cycles=1, filt_s=100)).empty


def test_tag_mapping_covers_sixteen_channels():
    assert len(TAGS) == 16 and len(set(TAGS.values())) == 16
