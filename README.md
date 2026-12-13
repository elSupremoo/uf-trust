# uf-trust: forecasting ultrafiltration fouling on field data, and knowing when to trust the forecast

A small, reproducible study on real plant data, using ultrafiltration (UF) pretreatment logs from a seawater
desalination field study at Port Hueneme, California (the deposit covers 422 days of operation, of which 261 have
logs fine-grained enough to resolve individual filtration cycles). It asks three questions. **How predictable is
membrane fouling over the coming hours and days, how much does the choice of evaluation split flatter the
answer, and can a forecast tell an operator when it should not be trusted?** The full write-up is
[`REPORT.md`](REPORT.md). Every number below is in [`results/tables.md`](results/tables.md).

## At a glance

| Question | Answer (13,054 filtration cycles, June 2012 to April 2015) |
|---|---|
| Does the evaluation split matter? | It decides the verdict. Gradient-boosted trees cut the error of a "no change" forecast by **30-52%** on a random split, **1-16%** on the original authors' split by day, and **not at all** forecasting forward in time (-2% at 6 and 24 hours, -30% at 72 hours). |
| When does the model fail? | Right after a membrane clean, when the membrane state is new. In the March-May 2014 test period it is clearly worse than "no change". In periods that resemble its training data it is 2-7% better at 6 and 24 hours. |
| Do the 90% intervals hold? | Only on the random split. Forward in time, conformalized quantile intervals cover 79-84% (63% in one period). Adaptive conformal inference restores about 90% at 6 and 24 hours by widening them, but not at 72 hours, where outcomes arrive too late to adapt. |
| Can it warn an operator? | Alarming when the upper end of the adaptive interval reaches a resistance threshold warned about **98%** of 24-hour crossings (all 38 episodes) while flagging 31% of samples. An alarm on the point forecast warned about 48%. The gain comes from the interval choosing a sensible margin, not from ranking risk better. |

![The same model, three ways of testing it](figures/split_comparison.png)

## Motivation

UF membranes in front of a reverse osmosis plant foul with every filtration cycle. Backwash removes part of the
fouling and the rest accumulates until a chemical clean. Operators set backwash and cleaning schedules from
experience and trend charts. Machine learning models of fouling exist, but they are usually scored on random
splits of data from one campaign, which say little about how a model behaves next season, when the water
changes. A forecast an operator acts on has to come with a reliable error bar and a clear signal for when to
ignore it.

In [crack-trust](https://github.com/elSupremoo/crack-trust) I measured how a vision model for infrastructure
inspection fails when conditions change and whether its uncertainty flags the failures. This study asks the
same questions of membrane plant data.

## Setup

| | |
|---|---|
| Data | Cohen, Zhou, Khan and Gu, *UF pre-treatment of seawater RO feedwater - performance data*, [doi:10.5068/D1310B](https://doi.org/10.5068/D1310B), CC0. Per-second and 10-second logs of flows, pressures, temperature, pH and turbidity from an integrated UF-RO system backwashed with RO concentrate. Details, checksums, file layouts and the instrument mapping (checked against the authors' resistance values) in [`docs/DATA.md`](docs/DATA.md). |
| Fouling signal | Membrane resistance from Darcy's law, computed as transmembrane pressure (UF inlet minus filtrate pressure) divided by feed flow and the viscosity of water at the measured temperature, in relative units. |
| Target | The change in resistance level (median starting resistance over the past hour, which smooths alternating operating modes) 6, 24 and 72 hours ahead, never across a clean or a gap in the logs. |
| Models | No change (persistence), the recent trend carried forward, and gradient-boosted trees on 14 features from the past (level and its recent change, time since the last clean or gap, temperature, flow, turbidity, within-cycle rise, backwash duration, time of day). Settings fixed in advance, identical for every split. |
| Splits | Random 80/20, the original authors' split by day, and forward in time with three rolling-origin folds (March-May 2014, June-September 2014, January-April 2015). |
| Intervals | 90% conformalized quantile regression (CQR), plus adaptive conformal inference (ACI) for the forward split, updated only as outcomes become known. |

## The data at a glance

Resistance at the start of each filtration cycle climbs over weeks and drops sharply at cleans. Orange marks the
days the original authors held out for testing. They sit inside the same fouling runs as their training days.

![13,054 filtration cycles over three years](figures/overview.png)

## Results

Mean absolute error of the change in resistance level (relative units, with the level itself mostly between 2 and 5).

| Horizon | Split | No change | Trend | Trees | Error reduction vs no change |
|---|---|---|---|---|---|
| 6 h | random | 0.098 | 0.127 | 0.069 | +30% |
| 6 h | authors' | 0.085 | 0.110 | 0.084 | +1% |
| 6 h | forward | 0.109 | 0.137 | 0.112 | -2% |
| 24 h | random | 0.108 | 0.248 | 0.072 | +33% |
| 24 h | authors' | 0.100 | 0.227 | 0.087 | +13% |
| 24 h | forward | 0.124 | 0.273 | 0.127 | -2% |
| 72 h | random | 0.152 | 0.709 | 0.074 | +52% |
| 72 h | authors' | 0.172 | 0.618 | 0.146 | +16% |
| 72 h | forward | 0.150 | 0.705 | 0.196 | -30% |

On the random split the gain grows with the horizon, the opposite of what forecasting difficulty implies, which means the model is interpolating between near-identical neighbouring cycles.

![Interval coverage by split and horizon](figures/coverage.png)

![Warning 24 hours before resistance crosses a threshold](figures/alerts.png)

Per-fold results, interval widths and the alarm table are in [`REPORT.md`](REPORT.md) and
[`results/tables.md`](results/tables.md).

## Limitations

* One field study (one integrated UF-RO pilot). Resistance in relative units because the membrane area is not
  in the data.
* Usable logs cover 261 days with gaps, so most segments end at a gap rather than a clean (4 cleans detected
  with an 80%-drop rule).
* Coagulant dose and most water-quality sensors are missing for most cycles, so the model sees little of what
  drives fouling.
* One model family with fixed settings. The alarm threshold (4.0 relative units) is illustrative, not the plant's.

## Reproduce

Python 3.13. Everything runs on a laptop CPU in minutes.

```
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # (bin/ instead of Scripts/ on Linux and macOS)
python scripts/download_data.py      # 356 MB from Zenodo, MD5 and SHA-256 verified
#   extract data/raw/data_in_UF-RO_system.rar into data/extracted/ (Windows: tar -xf ...; elsewhere: unrar or 7z)
python scripts/build_cycles.py       # data/processed/cycles.csv and files.csv
python scripts/explore.py            # figures/overview.png, figures/example_day.png
python scripts/run_forecast.py       # results/forecast_summary.csv, results/predictions/, results/config.json
python scripts/analyze_alerts.py     # results/alerts.csv, figures/alerts.png
python scripts/make_figures.py       # split comparison, coverage and forecast figures; results/tables.md
python -m pytest                     # unit tests
```

## Layout

| Path | Purpose |
|---|---|
| `src/uftrust/io.py` | readers for every file layout, instrument tag mapping |
| `src/uftrust/cycles.py` | filtration-cycle segmentation, resistance, backwash efficiency |
| `src/uftrust/features.py` | resistance level, segments (gaps and cleans), forecasting features and targets |
| `src/uftrust/conformal.py` | conformalized quantile regression, adaptive conformal inference with delayed feedback |
| `scripts/` | download, cycle extraction, forecasting, alarms, figures |
| `results/` | `forecast_summary.csv`, `tables.md`, `alerts.csv`, per-split predictions, `config.json` |
| `figures/` | the plots above |
| `docs/` | data sources and mapping, experiment plan, lab notebook |
| `REPORT.md` | the full write-up |

## License and attribution

The code is MIT licensed, copyright Supreme Dallakoti (see `LICENSE`). The data are CC0, by Yoram Cohen, Yang Zhou, Bilal Khan and
Han Gu (UCLA and collaborators). Please cite the dataset and the related papers listed in
[`docs/DATA.md`](docs/DATA.md).

```
@misc{cohen2021uf,
  author    = {Cohen, Yoram and Zhou, Yang and Khan, Bilal and Gu, Han},
  title     = {{UF} pre-treatment of seawater {RO} feedwater - performance data},
  year      = {2021},
  publisher = {Dryad},
  doi       = {10.5068/D1310B}
}
```
