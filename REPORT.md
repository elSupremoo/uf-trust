# Forecasting ultrafiltration fouling on field data: how much should an operator trust the forecast?

Supreme Dallakoti, December 2026. The code and data pipeline are in this repository.

## Summary

Using three years of ultrafiltration (UF) logs from a seawater desalination field study at Port Hueneme,
California, I extracted 13,054 filtration cycles and asked how well the membrane's resistance can be
forecast 6, 24 and 72 hours ahead, and how far those forecasts can be trusted. The same gradient-boosted model
looks very different depending on how it is tested. On a random split of samples it cuts forecast error
versus "no change" by 30-52%, and on the original authors' split by day by 1-16%. Forecasting forward in time, as
an operator would use it, it does not beat "no change" at all (-2% at 6 and 24 hours, -30% at 72 hours), and
it is clearly worse right after a membrane clean. Conformalized quantile intervals that hold their 90%
coverage on the random split cover only 79-84% forward in time and as little as 63% in one period. Adaptive
conformal inference restores about 90% at 6 and 24 hours by widening them, but cannot at 72 hours, where
outcomes arrive too late to adapt. Used as an alarm 24 hours before resistance crosses a threshold, the upper
end of the adaptive interval warned about 98% of crossings (all 38 crossing episodes) while flagging 31% of
samples, against 48% of crossings for an alarm on the point forecast. Most of that gain is the interval
choosing a sensible safety margin, not ranking risk better.

The practical lesson is that random and day-level splits of plant data overstate what a fouling model will do next season, and that a forecast an operator acts on should come with intervals that are checked forward in time and
allowed to adapt.

## 1. Data

**Source.** Cohen, Zhou, Khan and Gu, *UF pre-treatment of seawater RO feedwater - performance data*,
[doi:10.5068/D1310B](https://doi.org/10.5068/D1310B), CC0. The study ran an integrated UF-reverse osmosis
system in which the UF stage pretreats seawater and is backwashed with RO concentrate (Gao et al., 2016; Gu et
al., 2016, 2018). The deposit holds 180 log files (891 MB) in four layouts, covering per-second or 10-second records of
flows, pressures, temperature, pH and turbidity, plus processed and summary files. `docs/DATA.md` documents
every layout and quirk.

**Instrument mapping, checked.** The logs name instruments only by tag (PT-101, FE/FT-104, ...). Six processed
files list the same sixteen channels in the same order under descriptive names, which gives the mapping.
Resistance computed with it correlates at r = 0.72 with the authors' own "UF initial resistance" across 155
cycles of one processed file.

**A correction made before modeling.** On the first plot, one pressure rose steadily through every
filtration period and reset after backwash, and I first took it for fouling. Under the mapping it is the
filtrate-side *backwash* pressure, which rises as the RO-concentrate backwash reservoir fills. The fouling signal
used here is the transmembrane pressure (UF inlet minus filtrate pressure).

**Fouling signal.** Resistance follows Darcy's law, R = TMP / (mu J). The membrane area is not in the data,
so flux is replaced by the feed flow. Resistance is reported in relative units, consistent across the study.
Viscosity is that of water at the measured temperature.

**Cycles.** `scripts/build_cycles.py` splits each log into filtration periods (feed on, backwash off, at
least 5 minutes) and records starting and ending resistance, temperature, flow, turbidity where the sensor
was valid, and the following backwash. I used the 129 of 180 files sampled every 0.25-12 s, giving 13,054
cycles from June 2012 to April 2015 (261 days). One file repeated three neighbouring days. Its 214 duplicate
cycles were removed, since identical cycles on both sides of a split would leak.

**What the data look like.** Resistance at the start of each cycle climbs over weeks and drops sharply at
cleans (figure below). Within a day, cycles alternate between two resistance bands with slightly different
flow and filtration time, most likely alternating backwash modes. The rise within a single cycle is small
(median about 1.6% of the starting resistance). The slow climb is what matters operationally.

![13,054 filtration cycles over three years](figures/overview.png)

## 2. Forecasting setup

**Target.** Because of the alternating modes, the quantity forecast is the resistance *level*, defined as the median
starting resistance over the past hour of cycles. For a cycle at time t the target is the change in level
from t to t + h, for h = 6, 24 and 72 hours.

**Segments.** A segment ends at a gap of more than 6 hours without cycles or when the level falls below 80%
of its peak over the previous 12 hours (a clean). Forecasts never cross a segment boundary, because a clean is the operator's decision and the question is how resistance builds until the next one. This gives 88 segments
(4 ended by a detected clean, the rest by gaps in the logs) and 11,315, 8,603 and 4,205 forecast samples at
the three horizons.

**Features.** Every feature uses only cycles at or before t in the same segment. They are the current level, its change over the last 6 and 24 hours and the implied slopes, hours since the segment started, temperature and its 24-hour change, flow, turbidity (often missing), the median within-cycle rise and backwash duration over the last 6 hours, mean filtration time, and time of day.

**Models.** The methods are persistence ("no change"), the last 24-hour (else 6-hour) trend carried forward, and
gradient-boosted trees (scikit-learn `HistGradientBoostingRegressor`, absolute-error loss, settings fixed in
advance and identical for every split). 5% and 95% quantile models of the same kind give the base interval.

**Splits.**

* *Random.* An 80/20 split of samples. Neighbouring cycles, minutes apart and nearly identical, land on both sides.
* *Authors'.* The original `training/` and `test/` folders, a split by day. Test days sit between training
  days, inside the same fouling runs.
* *Forward.* Three rolling-origin folds, testing on March-May 2014, June-September 2014 and January-April
  2015, each trained only on samples whose target time ends at least a day before the test period.

**Intervals.** Conformalized quantile regression (CQR; Romano et al., 2019) at a 90% target, calibrated on a
held-out 20% of training data (the most recent 20% for forward folds). The forward split also gets adaptive conformal inference (ACI; Gibbs and Candes, 2021, gamma = 0.005 fixed in advance), updated only when each
outcome becomes known, h hours after its forecast.

## 3. Results

### 3.1 The split decides the verdict

Mean absolute error of the change in level (relative units, with the level itself mostly between 2 and 5).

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

![Error reduction versus no change, by split and horizon](figures/split_comparison.png)

The random split rewards the model for interpolating between near-identical neighbours. The gain even grows
with the horizon, which is the opposite of what forecasting difficulty implies and a sign of leakage through
autocorrelation. The authors' day-level split removes the nearest neighbours but keeps the same fouling runs,
and lands in between. Forward in time the model does not beat persistence overall.

The forward folds explain why. In the first test period (March-May 2014), which starts right after a clean
(the level fell from about 5 in late February to under 2 by mid-March, a membrane state the model had not
seen recently), the trees are clearly worse than persistence (6-hour error 0.099 vs 0.077). In the two later
periods, whose conditions resemble the training data, they are 2-7% better at 6 and 24 hours. At 72
hours they are worse in every fold. Carrying the recent trend forward is the worst method everywhere, because hour-to-hour noise and the alternating modes make short-term slopes unreliable.

### 3.2 Intervals under shift

| Horizon | Random, CQR | Authors', CQR | Forward, CQR | Forward, ACI |
|---|---|---|---|---|
| 6 h | 90.7% (0.30) | 88.2% (0.30) | 78.6% (0.32) | 90.1% (0.43) |
| 24 h | 89.9% (0.30) | 82.0% (0.28) | 84.3% (0.43) | 89.7% (0.49) |
| 72 h | 88.5% (0.32) | 66.7% (0.33) | 81.6% (0.66) | 81.1% (0.69) |

Coverage of the 90% intervals, with mean width in parentheses.

![Interval coverage by split and horizon](figures/coverage.png)

CQR keeps its promise only where its exchangeability assumption roughly holds, on the random split. On the
authors' split and forward in time it under-covers, by up to 23 points. In the June-September 2014 fold the
24-hour CQR interval covers only 63% of outcomes. ACI recovers 89-91% in every fold at 6 and 24 hours by
widening the interval by 14-33%. At 72 hours each outcome arrives three days after its forecast, too late for
ACI to react within a test period, and coverage stays near 81% (56% in the June-September fold).

![24-hour forecasts with CQR and ACI intervals, June-July 2014](figures/forecast_example.png)

### 3.3 When to warn the operator

The practical decision is whether resistance will cross a cleaning threshold soon. The plant's real trigger is
not in the data, so the threshold here is an illustrative 4.0 relative units, which the level exceeded in about
20% of the forward test samples. The case that matters is a new crossing, below the threshold now and above it 24 hours later. There were 515 such cases among 4,703 forward samples (11%), in 38 episodes (segment and day). Persistence can never
warn about one.

| Alarm rule | Samples alerted | Crossings warned | Precision | Episodes warned |
|---|---|---|---|---|
| Point forecast reaches 4.0 | 10.7% | 47.8% | 48.8% | 29 of 38 |
| Trend reaches 4.0 | 12.1% | 18.1% | 16.4% | 23 of 38 |
| Upper end of CQR interval reaches 4.0 | 30.0% | 96.1% | 35.0% | 36 of 38 |
| Upper end of ACI interval reaches 4.0 | 31.0% | 98.1% | 34.7% | 38 of 38 |

![Warning rate versus alert rate](figures/alerts.png)

Alarming on the upper end of the adaptive interval warned about every crossing episode, at the cost of
alerting on 31% of samples (about three times the point-forecast alarm). The trade-off curves show what the interval adds. Alarms on the point forecast plus a hand-tuned margin trace almost the same curve, so the gain
is that the interval chooses a reasonable margin without tuning, and ACI keeps it calibrated as conditions
change, not that it ranks risk better.

## 4. Discussion

**Evaluate plant models forward in time.** Fouling data are strongly autocorrelated and drift with season,
water quality and membrane state. A random split measures interpolation, and a day-level split inside the
same campaign still shares the run. Neither tells an operator what the model will do next month. Here the split changes the whole verdict, from "halves the error" to "no better than assuming no change".

**Know when the model is outside its experience.** The largest failures came right after a clean, when the
membrane and its fouling rate differed from what the model had seen. A deployed model needs a way to say so.
In this study the clearest signal was interval coverage collapsing, and ACI widening the interval in response.

**Intervals are a decision tool.** Their value for alarms was a calibrated default margin that keeps working
under drift. That is the same lesson as in [crack-trust](https://github.com/elSupremoo/crack-trust), where a
crack detector's calibrated uncertainty flagged most of the cracks it missed in haze at the cost of sending
more photos to a person.

## 5. Limitations

* **One field study.** One integrated UF-RO pilot with RO-concentrate backwash. Other plants, membranes and
  waters may behave differently.
* **Relative resistance.** The membrane area is not in the data, so resistance is in relative units. All
  comparisons are within this dataset.
* **Patchy logs.** Usable logs cover 261 days with gaps between files, so most segments end at a gap rather
  than a clean. Only 4 cleans were detected, and the clean rule (an 80% drop) is a heuristic.
* **Missing inputs.** Coagulant dose and chlorophyll appear only in a few processed files, and turbidity, pH
  and ORP sensors were often disconnected, so the model sees little of the feedwater quality that drives
  fouling. A model with those inputs could do better forward in time.
* **One model family, untuned.** Gradient-boosted trees with fixed settings. The same settings were used for
  every split so that only the evaluation changes. Neural or physics-informed models were not tried.
* **Illustrative threshold and correlated samples.** The 4.0 threshold is not the plant's, and consecutive
  samples are correlated, which is why alarms are also counted per episode.
* **The authors' own models are not reproduced.** Only their split is used. Their published accuracy is not
  compared here.

## 6. Reproduce

```
python scripts/download_data.py      # 356 MB from Zenodo, MD5 and SHA-256 verified
#   extract data/raw/data_in_UF-RO_system.rar into data/extracted/
python scripts/build_cycles.py       # 13,054 cycles -> data/processed/cycles.csv
python scripts/explore.py            # figures/overview.png, figures/example_day.png
python scripts/run_forecast.py       # results/forecast_summary.csv, results/predictions/
python scripts/analyze_alerts.py     # results/alerts.csv, figures/alerts.png
python scripts/make_figures.py       # remaining figures, results/tables.md
python -m pytest                     # unit tests
```

Everything runs on a laptop CPU in minutes. Seeds and model settings are in `results/config.json`. Every
number in this report is in `results/tables.md` or `results/forecast_summary.csv`.

## References

* Cohen, Y., Zhou, Y., Khan, B., Gu, H. (2021). UF pre-treatment of seawater RO feedwater - performance data.
  Dryad. https://doi.org/10.5068/D1310B
* Gao, L., Gu, H., Rahardianto, A., Christofides, P. D., Cohen, Y. (2017). Self-adaptive cycle-to-cycle control
  of in-line coagulant dosing in ultrafiltration for pre-treatment of reverse osmosis feed water.
  *Desalination*. https://doi.org/10.1016/j.desal.2016.09.024
* Gao, L., Rahardianto, A., Gu, H., Christofides, P. D., Cohen, Y. (2016). Novel design and operational control
  of integrated ultrafiltration - reverse osmosis system with RO concentrate backwash. *Desalination*.
  https://doi.org/10.1016/j.desal.2015.12.022
* Gu, H., Rahardianto, A., Gao, L., Christofides, P. D., Cohen, Y. (2016). Ultrafiltration with self-generated RO
  concentrate pulse backwash in a novel integrated seawater desalination UF-RO system. *Journal of Membrane
  Science*. https://doi.org/10.1016/j.memsci.2016.07.022
* Gu, H., Rahardianto, A., Gao, L., Caro, X., Giralt, J., Rallo, R., Christofides, P. D., Cohen, Y. (2018). Fouling
  indicators for field monitoring the effectiveness of operational strategies of ultrafiltration as
  pretreatment for seawater desalination. *Desalination*. https://doi.org/10.1016/j.desal.2017.11.038
* Romano, Y., Patterson, E., Candes, E. (2019). Conformalized quantile regression. *NeurIPS*.
* Gibbs, I., Candes, E. (2021). Adaptive conformal inference under distribution shift. *NeurIPS*.
