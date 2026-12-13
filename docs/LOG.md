# Lab notebook

Dated entries, newest last. What was done, what was decided and why, and anything surprising.

## 2026-12-12

**Goal.** Forecast ultrafiltration fouling cycle to cycle on real field data from a seawater
desalination plant, test how much the evaluation split flatters the forecasts, and measure when a
forecast can be trusted enough to act on. These are the questions of crack-trust, applied to membrane operation.

**Data.** Cohen et al., "UF pre-treatment of seawater RO feedwater - performance data" (Port Hueneme,
UCLA), CC0. Dryad's API now needs a token to download, so the archive came from the identical Zenodo
mirror. It matches both Zenodo's MD5 and Dryad's SHA-256. 180 files, 891 MB, in the authors' `training/`
(150) and `test/` (30) folders.

**Formats.** Four layouts plus one RO-side log (`docs/DATA.md`). Wrote `src/uftrust/io.py` to read all of
them into canonical column names.

**Instrument mapping, and a correction.** The tag names (PT-101, FE/FT-104, ...) are not documented,
but six processed files list the same sixteen channels in the same order with descriptive names, which
gives the mapping. On the first plot of one day, one pressure (PT-103) rose steadily through every
filtration period and reset after backwash, and I first read it as fouling. Under the mapping, PT-103 is
the filtrate-side backwash pressure. This plant backwashes with RO concentrate, and that pressure rises
as the backwash reservoir fills. The fouling signal is TMP = UF inlet pressure (PT-101) minus filtrate
pressure (PT-104). Resistance computed from it correlates at r = 0.72 with the authors' "UF Initial
Resistance" over 155 cycles of one processed file, and both rise cycle to cycle.

**Split.** The authors' test files are days scattered between training days from 2012 to 2015, not a
forward-in-time split. Cycles on neighbouring days share season and water quality, so this split may be
optimistic for a model deployed going forward. Q2 tests this.

**Quirks.** Some file names do not match the dates inside (`training/20120308.csv` starts on
2012-06-22). Turbidity, ORP and pH sensors are disconnected in some files.

## 2026-12-12. The full cycle table

**Coverage.** The first pass kept only per-second files and found 1,133 cycles (June 2012 to June
2013). 68 files, most of 2013-2015, are sampled every 10 s, which is plenty for cycles of 5 minutes or
more, so the limit is now 0.25-12 s. Files that are not UTF-8 are read as Latin-1, ragged rows are
skipped and corrupt timestamps are dropped. The result is **13,054 cycles from 129 of 180 files, June 2012 to
April 2015, 261 days** (`data/processed/files.csv` gives the reason for every skipped file, such as daily
summaries, processed files without timestamps, four files corrupted inside, the RO-side log).

**Duplicates.** `20140705.csv` repeats 2014-07-02 to 07-04, which are also in their own files, so 214
cycles appeared twice. `build_cycles.py` now keeps one copy per start time (30 s tolerance), preferring
the finer-sampled file. Left in, these would have leaked identical cycles across any split.

**Two operating modes.** Within single files, cycles alternate between two resistance bands (on
2014-07-03 about 4.2 and 3.7) with slightly different flow (19.0 vs 19.8 gpm) and filtration time (490
vs 460 s). This is plant operation (most likely alternating backwash modes in the integrated UF-RO
design), not duplication. Features describing the previous backwash will be needed.

**What the data look like** (`figures/overview.png`). Resistance at the start of each cycle climbs
steadily over weeks and then drops sharply, most likely at chemical cleans or membrane changes. The rise
within a single cycle is small (median about 1.6% of the starting resistance) and noisy. The slow,
irreversible climb dominates. The authors' test days sit inside the same fouling runs as their training
days, next to near-identical neighbours, which supports testing a forward-in-time split.

**Plan change.** The primary target is now the resistance trajectory hours to days ahead and the time until it
crosses a cleaning threshold, which is the decision an operator makes. The within-cycle rise and
backwash efficiency become secondary targets (backwash efficiency is only measurable on the 789 cycles
whose rise exceeds 5% of the starting resistance).

## 2026-12-12. Forecasting, intervals and alarms

**Setup decisions, made before running.** The target is the change in the 1-hour resistance level over 6, 24 and 72
hours, within a segment (segments end at gaps over 6 hours or a drop below 80% of the 12-hour peak).
Models: persistence, trend, gradient-boosted trees with fixed settings shared by every split. Splits are random, the authors' day split, three forward folds. Intervals are CQR at 90%, plus ACI with gamma = 0.005 on the
forward split, updated only when outcomes are known.

**Bugs caught by tests.** The first segmentation rule counted every cycle for 12 hours after a clean as
another clean (75 segments in a 3-segment test), and then re-triggered from mixed post-clean levels. The fix is that
the peak resets at each new segment, and levels from the first two hours after a reset are ignored.

**Results** (`results/tables.md`):

* The split decides the verdict. Trees against persistence give an error reduction of +30/+33/+52% (random), +1/+13/+16%
  (authors'), -2/-2/-30% (forward) at 6/24/72 h. The random-split gain grows with horizon, a sign of interpolation
  between near-identical neighbours.
* Forward fold 1 (March-May 2014, right after a clean) is where the trees fail (0.099 vs 0.077 at 6 h).
  Folds 2 and 3 are 2-7% better than persistence at 6 and 24 h. Worse at 72 h in every fold.
* CQR covers 90.7/89.9/88.5% on the random split, but 78.6/84.3/81.6% forward (63% in fold 2 at 24 h).
  ACI restores 90.1/89.7% at 6/24 h, widening the interval by 14-33%. At 72 h it stays at 81.1% because
  each outcome arrives three days late. ACI's level occasionally fell low enough that the exact interval
  would be infinite. Those are capped at the largest observed score (reported in the summary).
* Alarms 24 h before the level crosses 4.0 (illustrative threshold), among samples below it now. The point forecast warns about 47.8% of crossings at a 10.7% alert rate. The upper end of the ACI interval
  98.1% (38 of 38 episodes) at 31.0%. The trade-off curves of point-forecast-plus-margin and interval upper
  ends nearly coincide, so the interval's value is choosing the margin, not better ranking.

The write-up is `REPORT.md`.
