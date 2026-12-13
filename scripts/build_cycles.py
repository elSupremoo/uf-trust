"""Read every UF log in the archive and write one row per filtration cycle.

Usage:
    python scripts/build_cycles.py

Writes data/processed/cycles.csv (duplicates from overlapping files removed) and data/processed/files.csv (one row per file: layout, rows, first
timestamp, sampling interval, whether it was used, and why not if skipped). Files sampled every 0.25-12 s
are used; processed files without timestamps and coarser summaries are listed but not used.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from uftrust.cycles import extract_cycles  # noqa: E402
from uftrust.io import read_log  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "extracted" / "data in UF-RO system"
OUT = ROOT / "data" / "processed"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files, cycles = [], []
    paths = sorted(SRC.glob("training/*")) + sorted(SRC.glob("test/*"))
    for p in paths:
        info = {"file": p.name, "authors_split": p.parent.name, "name_date": p.stem[:8]}
        try:
            df = read_log(p)
        except Exception as e:  # noqa: BLE001
            info.update(layout="unreadable", used=False, reason=f"{type(e).__name__}: {e}"[:120])
            files.append(info)
            print(f"{p.parent.name}/{p.name}: unreadable ({info['reason']})")
            continue
        if df is None:
            info.update(layout="ro_side", used=False, reason="RO-side log, not UF")
            files.append(info)
            continue
        info.update(layout=df.attrs["layout"], rows=len(df))
        if "time" not in df or df["time"].isna().all():
            info.update(used=False, reason="no timestamps (processed file)")
            files.append(info)
            continue
        step = df["time"].diff().dt.total_seconds().median()
        info.update(first_time=df["time"].iloc[0], sample_s=step)
        if not (0.25 <= step <= 12.0):
            info.update(used=False, reason=f"sampling every {step:.0f} s: too coarse for cycle metrics")
            files.append(info)
            continue
        cyc = extract_cycles(df, sample_s=step)
        info.update(used=len(cyc) > 0, cycles=len(cyc), reason="" if len(cyc) else "no complete filtration cycle")
        if len(cyc):
            cyc["authors_split"] = p.parent.name
            cyc["sample_s"] = step
            cycles.append(cyc)
        files.append(info)
        print(f"{p.parent.name}/{p.name}: {info['layout']}, {len(df)} rows, {len(cyc)} cycles")
    files = pd.DataFrame(files)
    files.to_csv(OUT / "files.csv", index=False)
    allc = pd.concat(cycles, ignore_index=True)
    # Some files overlap in time (e.g. 20140705.csv repeats 2014-07-02 to 07-04), so the same cycle can
    # appear twice. Keep one copy per start time (30 s tolerance), preferring the finer-sampled file.
    allc["_ts"] = allc["t_start"].dt.round("30s")
    before = len(allc)
    allc = allc.sort_values(["_ts", "sample_s"]).drop_duplicates("_ts", keep="first")
    print(f"removed {before - len(allc)} duplicate cycles from overlapping files")
    allc = allc.drop(columns="_ts").sort_values("t_start").reset_index(drop=True)
    allc.to_csv(OUT / "cycles.csv", index=False)
    used = files[files["used"] == True]  # noqa: E712
    print(f"\n{len(allc)} cycles from {len(used)} of {len(files)} files "
          f"({allc['t_start'].min()} to {allc['t_start'].max()}); skipped: "
          f"{files.loc[files['used'] != True, 'reason'].value_counts().to_dict()}")  # noqa: E712


if __name__ == "__main__":
    main()
