# eia-weekly-monthly-gap

How far do the EIA's weekly U.S. oil inventory numbers sit from the monthly count that later replaces them, and can a simple, out of sample bias correction close the gap?

Built as a small, independent study for [Axis](https://www.ycombinator.com/companies/axis-2) (YC W26, New York), which is building an AI analytical layer for commodities trading desks. Its [launch post](https://www.ycombinator.com/launches/PYW-axis-an-ai-system-for-institutional-trading-desks) lists regional demand and inventory among the inputs a desk watches. The weekly EIA inventory report is one of the most watched of those inputs, so any model or agent that reads it should know how the weekly number compares with the benchmark.

## The problem

Every Wednesday the EIA publishes the Weekly Petroleum Status Report (WPSR), with U.S. stocks of crude oil, gasoline, distillate, and other products. About two months after each month ends, the Petroleum Supply Monthly (PSM) publishes end-of-month stocks from a fuller survey. The weekly series is fast, while the monthly series is the benchmark. If the two disagree in a steady direction, a model fed only the weekly number carries that error.

## What I built

`src/reconcile.py` reads the EIA history files in `data/raw/` (downloaded 2026-12-18 from `https://www.eia.gov/dnav/pet/hist_xls/<code>.xls`) and, for each product:

1. Interpolates the weekly series (weeks end on Friday) linearly to the last calendar day of each month.
2. Compares it with the PSM end-of-month stock for January 2005 through September 2026 (261 months, the span where the monthly crude excluding SPR series exists).
3. Measures the level gap (monthly minus weekly), its sign and size, and how well the weekly series tracks month-over-month changes.
4. Tests an out of sample bias correction. For month t, it adds the average gap over the 12 months ending at t-3 (the PSM for a month comes out about two months later, so only those gaps are known in real time) and checks whether that lands closer to the PSM.

Series used are commercial crude oil excluding SPR (WCESTUS1 vs MCESTUS1), total motor gasoline (WGTSTUS1 vs MGTSTUS1), distillate fuel oil (WDISTUS1 vs MDISTUS1), and the Strategic Petroleum Reserve as a control (WCSSTUS1 vs MCSSTUS1). The SPR is government-held and measured directly, so its gap shows how much error the interpolation itself adds.

## Results

Gap is monthly PSM minus weekly, at month-end. Positive means the weekly number was too low. Figures are millions of barrels unless noted.

| Product | Months | Mean gap | Median abs gap | Monthly above weekly | Years with positive mean gap |
|---|---|---|---|---|---|
| Gasoline | 261 | 2.1 | 2.4 | 83.9% | 21 of 22 |
| Distillate | 261 | 2.1 | 2.5 | 80.8% | 21 of 22 |
| Crude excl. SPR | 261 | 0.4 | 3.5 | 55.2% | 13 of 22 |
| SPR (control) | 261 | 0.004 | 0.003 | 36.4% | 14 of 22 |

- **Gasoline and distillate run low in the weekly data almost every year.** Weekly gasoline stocks sat below the monthly count in 83.9% of months and distillate in 80.8%. Both had a positive average gap in 21 of 22 years.
- **Crude flipped direction.** From 2012 through 2021 the monthly count was above the weekly one on average every year. Since 2022 it has been below, and in 2026 the weekly number sat 6.7 million barrels above the PSM on average, with the monthly count above the weekly one in only 11.1% of 2026 months. This repo only measures the flip. It doesn't explain it.
- **Size relative to normal movement.** The median month-end crude gap (3.5 million barrels, 0.87% of stocks) equals 1.21 weeks of typical week-to-week change. For distillate it is 1.55 weeks.
- **Month-over-month changes.** For distillate, the error in the weekly-implied monthly change is 58.6% of the median monthly change, and the weekly series gets the direction of the monthly change wrong in 20.0% of months. For gasoline that error is 32.9% and the direction is wrong in 8.5% of months.
- **Bias correction, out of sample (247 months tested).** Adding the trailing 12-month gap, lagged 3 months, cuts the median absolute miss by 36.5% for gasoline and 32.4% for distillate, and by 9.3% for crude, where the bias changes sign. On the SPR control, where there is no steady bias, the same correction makes things worse (median miss 2.0 thousand barrels raw vs 95.6 corrected). So the correction should only be used where the bias persists.

Full outputs are in `results/summary.json`, `results/monthly_gaps.csv` (every month and product), and `results/yearly_bias.csv`.

## How it could plug in

An agent that reads the weekly report could keep a running gap per product and attach a "PSM-adjusted" estimate and an error band next to each weekly stock number, and flag weeks where a reported build or draw is smaller than the usual weekly-to-monthly gap.

## How to run

```
python3.12 -m venv .venv
.venv/bin/pip install pandas xlrd pytest
.venv/bin/python src/reconcile.py
.venv/bin/python -m pytest -q
```

`tests/test_readme_numbers.py` fails if any headline number in this README doesn't match `results/`.

## Limits

- PSM values here are the current vintage, downloaded 2026-12-18, so they include later revisions. Someone working at month t would have seen earlier PSM figures, which makes the out of sample test approximate.
- Weekly values are as stored in EIA's history files today. I did not rebuild what each Wednesday report said on its release day.
- Linear interpolation to month-end adds a small error. The SPR control (median gap 0.003 million barrels) suggests it is minor next to the product gaps.
- U.S. totals only. No PADD-level or Cushing split yet.
- This is a data reconciliation study. It makes no claim about prices or trading.

## Data and license

U.S. Energy Information Administration data, which is public domain U.S. government work. Code is MIT licensed.
