# Experiment plan

## Questions

1. **How predictable is fouling?** Resistance climbs over weeks and drops at cleans
   (`figures/overview.png`). Primary: forecast resistance at cycle start hours to days ahead, and the
   time until it crosses a cleaning threshold. Secondary: the rise within the next cycle and how much of
   it the backwash removes (backwash efficiency, measurable on the 789 cycles with a rise above 5%).
2. **How much does the evaluation split matter?** Compare a random split of cycles, the authors' split
   by day, and a forward-in-time split (train on earlier periods, test on later ones). Cycles from the
   same day and season look alike, so random splits should be optimistic. The forward split is what an
   operator deploying a model would face.
3. **Can the model say how sure it is?** Prediction intervals from quantile regression and split
   conformal prediction (including conformalized quantile regression), and adaptive conformal inference
   for drifting data. Measure interval coverage and width under each split, especially the forward one.
4. **When should an operator step in?** Turn forecasts into alerts, for example "resistance will pass a
   cleaning threshold within the next N cycles" or "this backwash will recover less than X%", and
   measure missed events against alert rate, the same trade-off as the review rate in crack-trust.

The emphasis is careful measurement on real plant data rather than a state-of-the-art fouling model.

## Protocol

* Unit of analysis: one filtration cycle (`data/processed/cycles.csv`), with features from the current
  cycle, the last few cycles and conditions (flow, temperature, turbidity and pH where valid, backwash
  settings, time since the start of the run).
* Baselines: persistence (repeat the last cycle), a moving average, linear trend within the run.
* Models: gradient-boosted trees (scikit-learn `HistGradientBoostingRegressor`), quantile versions for
  intervals. A small neural network only if it clearly helps.
* Splits: random (cycles), by day (the authors' `training/` and `test/`), and forward-in-time (blocked by
  calendar period, with a gap so no test cycle sits next to a training cycle).
* Seeds and settings fixed before evaluation. Every run writes its predictions so every table and figure
  can be rebuilt without retraining.

## Status

| Part | State |
|---|---|
| Download, checksums, readers for all file layouts, instrument mapping checked against the authors' numbers | done |
| Cycle extraction: 13,054 cycles from 129 files, June 2012 to April 2015, duplicates removed | done |
| Exploratory figures (`figures/overview.png`, `figures/example_day.png`) | done |
| Q1-Q2: forecasts at 6, 24 and 72 h under random, authors' and forward splits | done |
| Q3: CQR and ACI intervals | done |
| Q4: alarms before a threshold crossing | done |
| Write-up (`REPORT.md`) | done |
| Secondary targets (within-cycle rise, backwash efficiency) | not done; see REPORT.md limitations |
