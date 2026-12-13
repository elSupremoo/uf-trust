"""Readers for the Port Hueneme UF log files.

The archive mixes four layouts:

1. Standard CSV: a header row of instrument tags (FE/FT-100, PT-101, ...), a units row, then one row per
   second with an Excel serial timestamp ("Time") and seconds since the start ("Time Elapsed").
2. Excel files whose rows hold the same tag columns as one space-separated text cell.
3. Excel files with proper tag columns ("TIME" plus tags).
4. Processed files (CSV or Excel) with descriptive column names, a units row, sometimes a text row with
   chemical doses, and extra columns (initial resistance, cycle, coagulant dose).

One file (training/20121001.xlsx) logs the RO side of the plant (FE/FT-202, Con/Cont-201, ...). RO-side
files are recognized and skipped.

`read_log` returns a DataFrame with canonical column names (see CANONICAL) and a `time` column of
pandas Timestamps, or None for files that are not UF logs.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

# Instrument tag -> canonical name. The mapping comes from the processed files, which list the same
# sixteen channels in the same order under descriptive names (see docs/DATA.md).
TAGS = {
    "FE/FT-100": "uf_inflow_gpm",
    "FE/FT-101": "e1_inflow_gpm",
    "FE/FT-102": "e2_inflow_gpm",
    "FE/FT-103": "e3_inflow_gpm",
    "FE/FT-104": "backwash_flow_gpm",
    "pH/pHT-100": "filtrate_ph",
    "ORP/ORPT-100": "orp_mv",
    "PT-100": "mf_transfilter_psi",
    "PT-101": "uf_inlet_psi",
    "PT-102": "uf_feedside_backwash_psi",
    "PT-103": "uf_filtrateside_backwash_psi",
    "PT-104": "uf_filtrate_psi",
    "PT-100x": "mf_inlet_psi",
    "Tu/TuT-100": "feed_turbidity_ntu",
    "VFD-100-FB": "feed_pump_rpm",
    "TE/TT-100": "filtrate_temp_c",
}
DESCRIPTIVE = {
    "UF Inflow Rate": "uf_inflow_gpm",
    "UF Element 1 (E1) Inflow rate": "e1_inflow_gpm",
    "UF Element 2 (E2) Inflow rate": "e2_inflow_gpm",
    "UF Element 3 (E3) Inflow rate": "e3_inflow_gpm",
    "UF Backwash Flow Rate": "backwash_flow_gpm",
    "Filtrate pH": "filtrate_ph",
    "ORP": "orp_mv",
    "MF Trans-filter Pressure": "mf_transfilter_psi",
    "UF Inlet Filtration Pressure": "uf_inlet_psi",
    "UF Feed-Side Backwash Pressure": "uf_feedside_backwash_psi",
    "UF filtrate side backwash Pressure": "uf_filtrateside_backwash_psi",
    "UF Filtrate-side Pressure": "uf_filtrate_psi",
    "MF Inlet Pressure": "mf_inlet_psi",
    "UF Feedwater Turbidity": "feed_turbidity_ntu",
    "UF Feed Pump RPM": "feed_pump_rpm",
    "Filtrate Temperature": "filtrate_temp_c",
    "UF Initial Resistance": "label_initial_resistance",
    "Initial UF Resistance": "label_initial_resistance",
    "Cycle": "label_cycle",
    "Coagulant Dose": "coagulant_dose",
}
CANONICAL = list(dict.fromkeys(TAGS.values()))
RO_TAG = re.compile(r"FE/FT-20\d|Con/Cont-20\d|PT-20\d")
EXCEL_EPOCH = pd.Timestamp("1899-12-30")


def _excel_time(x):
    days = pd.to_numeric(x, errors="coerce")
    days = days.where((days > 40000) & (days < 44000))  # 2009-2020; anything else is a corrupt stamp
    return EXCEL_EPOCH + pd.to_timedelta(days, unit="D")


def _read_csv(path, **kw):
    """Some files are not UTF-8 and a few have ragged rows; read them as Latin-1 and skip bad lines."""
    try:
        return pd.read_csv(path, low_memory=False, on_bad_lines="skip", **kw)
    except UnicodeDecodeError:
        return pd.read_csv(path, low_memory=False, on_bad_lines="skip", encoding="latin-1", **kw)


def _finish(df, layout, path):
    for c in CANONICAL:
        if c not in df:
            df[c] = np.nan
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["uf_inflow_gpm", "uf_inlet_psi", "uf_filtrate_psi"], how="all")
    df.attrs.update({"layout": layout, "file": Path(path).name})
    return df.reset_index(drop=True)


def _from_tags(raw, path, layout):
    raw.columns = [str(c).strip() for c in raw.columns]
    time_col = next((c for c in raw.columns if c.lower() == "time"), None)
    df = raw.rename(columns=TAGS)
    if time_col is not None:
        df["time"] = _excel_time(df[time_col])
    return _finish(df, layout, path)


def read_log(path):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, encoding="latin-1") as fh:
            first = fh.readline()
        if RO_TAG.search(first):
            return None
        if first.startswith("UF Inflow Rate"):
            raw = _read_csv(path)
            df = raw.rename(columns=DESCRIPTIVE)
            df = df[pd.to_numeric(df["uf_inflow_gpm"], errors="coerce").notna()]
            return _finish(df, "processed", path)  # processed files carry no timestamps
        if first.startswith("Time,"):
            raw = _read_csv(path, skiprows=[1])
            return _from_tags(raw, path, "standard_csv")
        # no header row: the standard columns without names
        cols = ["Time", "Time Elapsed"] + list(TAGS)
        raw = _read_csv(path, header=None, names=cols)
        return _from_tags(raw, path, "headerless_csv")

    if path.suffix.lower() in (".xlsx", ".xls"):
        raw = pd.read_excel(path, header=0, engine="openpyxl")
        header = " ".join(str(c) for c in raw.columns)
        if RO_TAG.search(header):
            return None
        if raw.shape[1] == 1:  # one space-separated text cell per row
            names = str(raw.columns[0]).split()
            rows = raw.iloc[:, 0].astype(str).str.split(expand=True)
            rows = rows.iloc[:, :len(names)]
            rows.columns = names[:rows.shape[1]]
            return _from_tags(rows, path, "excel_text")
        if "UF Inflow Rate" in raw.columns:
            df = raw.rename(columns=DESCRIPTIVE)
            df = df[pd.to_numeric(df["uf_inflow_gpm"], errors="coerce").notna()]
            return _finish(df, "processed", path)
        return _from_tags(raw, path, "excel_columns")
    return None
