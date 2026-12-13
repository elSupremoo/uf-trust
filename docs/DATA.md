# Data

## Source

Cohen, Y., Zhou, Y., Khan, B. and Gu, H. *UF pre-treatment of seawater RO feedwater - performance data.*
https://doi.org/10.5068/D1310B. Deposited on Dryad (version 8) and mirrored on Zenodo (record 4630769).
**License: CC0 1.0** (public domain dedication), so derived data, models and weights can be published.

The data come from a field study of an integrated ultrafiltration (UF) and reverse osmosis (RO) seawater
desalination system at Port Hueneme, California, run by Yoram Cohen's group at UCLA. The UF stage
pretreats seawater for the RO stage and is backwashed with RO concentrate. The deposit describes 422
days of UF operation over a wide range of water quality and coagulant doses. Related papers by the same
group:

* Gao, Gu, Rahardianto, Christofides, Cohen (2017). Self-adaptive cycle-to-cycle control of in-line
  coagulant dosing in ultrafiltration for pre-treatment of reverse osmosis feed water. *Desalination*.
  https://doi.org/10.1016/j.desal.2016.09.024 (listed by Dryad as the primary article)
* Gao, Rahardianto, Gu, Christofides, Cohen (2016). Novel design and operational control of integrated
  ultrafiltration - reverse osmosis system with RO concentrate backwash. *Desalination*.
  https://doi.org/10.1016/j.desal.2015.12.022
* Gu, Rahardianto, Gao, Christofides, Cohen (2016). Ultrafiltration with self-generated RO concentrate
  pulse backwash in a novel integrated seawater desalination UF-RO system. *Journal of Membrane Science*.
  https://doi.org/10.1016/j.memsci.2016.07.022
* Gu, Rahardianto, Gao, Caro, Giralt, Rallo, Christofides, Cohen (2018). Fouling indicators for field
  monitoring the effectiveness of operational strategies of ultrafiltration as pretreatment for seawater
  desalination. *Desalination*. https://doi.org/10.1016/j.desal.2017.11.038

## Getting it

`python scripts/download_data.py` downloads `data_in_UF-RO_system.rar` (356.1 MB) from Zenodo and checks
it against both the MD5 Zenodo publishes (`317ba90d029d86fd7d69208c53b3c4d6`) and the SHA-256 Dryad
publishes (`d71e75ac5f9bd5bbb706b75a16350fcbb48180b8d1ed2df6c2413873c48fc28d`). Both match, so the two
deposits hold the same file. Dryad's API now requires an access token to download, hence the Zenodo
mirror. Extract with any RAR-capable tool (Windows' built-in `tar.exe` works). The archive holds 180 files, 891 MB, in
`training/` (150) and `test/` (30), the split used by the original authors.

## File layouts

| Layout | Files | Notes |
|---|---|---|
| Standard CSV | most | Header of instrument tags, a units row, one row per second. `Time` is an Excel serial date; `Time Elapsed` is seconds since the start. |
| Headerless CSV | a few | The same columns with no header row. |
| Excel, one text cell per row | several | Each row is a single space-separated string with the tag names in the header cell. |
| Excel, proper columns | a few | `TIME` plus tag columns. |
| Processed | 3 CSV, 3 Excel | Descriptive column names, a units row, sometimes a text row of chemical doses ("NaOCl (PPM): 5 NaMBS (PPM): 15"), and extra columns: UF initial resistance, cycle number, coagulant dose, chlorophyll. No timestamps; downsampled. |
| RO side | 1 (`training/20121001.xlsx`) | Logs the RO stage (FE/FT-202, Con/Cont-201..205, PT-200..203). Skipped. |

`data/processed/files.csv` (written by `scripts/build_cycles.py`) lists every file with its layout, row
count, first timestamp and whether it was used.

## Instrument mapping

The processed files list the same sixteen channels, in the same order, under descriptive names. That
gives the mapping:

| Tag | Channel | Canonical name |
|---|---|---|
| FE/FT-100 | UF inflow rate (gpm) | `uf_inflow_gpm` |
| FE/FT-101, -102, -103 | inflow to UF elements 1, 2, 3 (gpm) | `e1_inflow_gpm` ... |
| FE/FT-104 | UF backwash flow rate (gpm) | `backwash_flow_gpm` |
| pH/pHT-100 | filtrate pH | `filtrate_ph` |
| ORP/ORPT-100 | ORP (mV) | `orp_mv` |
| PT-100 | MF trans-filter pressure (psig) | `mf_transfilter_psi` |
| PT-101 | UF inlet filtration pressure (psig) | `uf_inlet_psi` |
| PT-102 | UF feed-side backwash pressure | `uf_feedside_backwash_psi` |
| PT-103 | UF filtrate-side backwash pressure | `uf_filtrateside_backwash_psi` |
| PT-104 | UF filtrate-side pressure | `uf_filtrate_psi` |
| PT-100x | MF inlet pressure | `mf_inlet_psi` |
| Tu/TuT-100 | UF feedwater turbidity (NTU) | `feed_turbidity_ntu` |
| VFD-100-FB | UF feed pump speed | `feed_pump_rpm` |
| TE/TT-100 | filtrate temperature (deg C) | `filtrate_temp_c` |

**Check against the authors' numbers.** In the processed file `training/20130816.csv`, resistance
computed from this mapping (TMP = PT-101 - PT-104, normalized by flow and the viscosity of water at the
filtrate temperature) correlates at r = 0.72 with the authors' own "UF Initial Resistance" across 155
cycles, and both rise from cycle to cycle. An early reading of the raw plots took the steadily rising
PT-103 for fouling. Under this mapping PT-103 is the filtrate-side *backwash* pressure, which rises as
the RO-concentrate backwash reservoir fills. It is not used as a fouling signal.

## Sensor quality

Some channels are not usable in some files. Turbidity reads a constant -2.5 NTU and ORP a constant
-1750 mV when disconnected, and pH sits near 0 with spikes. `cycles.py` only reports turbidity and pH
for a cycle when more than half its readings are physically plausible (0-1000 NTU, pH 4-11). Otherwise
they are missing.

## Known quirks

* File names are dates (`YYYYMMDD`), but the timestamps inside do not always match them. For example,
  `training/20120308.csv` starts on 2012-06-22. Timestamps inside the files are used; `files.csv` keeps
  both.
* The authors' train / test split is by file (day), with test days scattered between training days
  from 2012 to 2015. It is not a forward-in-time split. See `docs/EXPERIMENT_PLAN.md`.
* Coagulant dose appears only in the processed files, so most cycles have no dose recorded.

## Derived data

13,054 filtration cycles from 129 of the 180 files, June 2012 to April 2015 (261 days). Files sampled
every 0.25-12 s are used. Daily summaries, processed files without timestamps, four files corrupted
inside and the RO-side log are skipped, each with its reason in `data/processed/files.csv`. One file
(`20140705.csv`) overlaps three neighbouring days. The 214 duplicated cycles are removed.

`data/processed/cycles.csv`, one row per filtration cycle (`src/uftrust/cycles.py` documents every column) holds the start time, duration, flow, temperature, TMP and relative resistance at the start and end of
filtration, the rise within the cycle, the next cycle's starting resistance, the irreversible rise,
backwash efficiency, the following backwash's duration and flow, and turbidity and pH where valid.
