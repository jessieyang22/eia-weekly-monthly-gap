"""Reconcile EIA weekly inventory estimates (WPSR) against the monthly
Petroleum Supply Monthly (PSM) benchmark.

For each product, the weekly series (week-ending Friday) is linearly
interpolated to the last calendar day of each month, then compared with the
monthly end-of-month stock. Outputs go to results/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "results"

PRODUCTS = {
    "crude_ex_spr": ("WCESTUS1", "MCESTUS1", "Commercial crude oil (excl. SPR)"),
    "gasoline": ("WGTSTUS1", "MGTSTUS1", "Total motor gasoline"),
    "distillate": ("WDISTUS1", "MDISTUS1", "Distillate fuel oil"),
    "spr_control": ("WCSSTUS1", "MCSSTUS1", "Strategic Petroleum Reserve (control)"),
}
START = "2005-01"  # first month the monthly crude excl. SPR series exists
RECENT_START = "2021-10"  # last 60 months of overlap
LAG = 3  # months until a PSM gap is known
WINDOW = 12  # trailing months averaged for the bias estimate


def read_eia_xls(path: Path) -> pd.Series:
    df = pd.read_excel(path, sheet_name="Data 1", header=2)
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"])
    df = df.dropna()
    return df.set_index("date")["value"].astype(float).sort_index()


def weekly_at_month_end(weekly: pd.Series, month_ends: pd.DatetimeIndex) -> pd.Series:
    """Linear interpolation of the weekly series at each month-end date.
    Month-ends outside the weekly range are dropped."""
    x = weekly.index.values.astype("datetime64[D]").astype(np.int64)
    t = month_ends.values.astype("datetime64[D]").astype(np.int64)
    ok = (t >= x.min()) & (t <= x.max())
    vals = np.interp(t[ok], x, weekly.values)
    return pd.Series(vals, index=month_ends[ok])


def weekly_nearest(weekly: pd.Series, month_ends: pd.DatetimeIndex) -> pd.Series:
    idx = weekly.index.get_indexer(month_ends, method="nearest")
    return pd.Series(weekly.values[idx], index=month_ends)


def analyze(key: str) -> tuple[dict, pd.DataFrame]:
    wcode, mcode, label = PRODUCTS[key]
    weekly = read_eia_xls(RAW / f"{wcode}.xls")
    monthly = read_eia_xls(RAW / f"{mcode}.xls")
    monthly.index = monthly.index.to_period("M")
    monthly = monthly[monthly.index >= pd.Period(START, "M")]
    month_ends = monthly.index.to_timestamp(how="end").normalize()

    w_interp = weekly_at_month_end(weekly, month_ends)
    w_near = weekly_nearest(weekly, month_ends)
    df = pd.DataFrame(
        {
            "monthly_psm": monthly.values,
            "weekly_interp": w_interp.reindex(month_ends).values,
            "weekly_nearest": w_near.values,
        },
        index=monthly.index,
    ).dropna()
    df["gap"] = df["monthly_psm"] - df["weekly_interp"]
    df["gap_nearest"] = df["monthly_psm"] - df["weekly_nearest"]
    df["gap_pct"] = 100 * df["gap"] / df["monthly_psm"]
    df["d_monthly"] = df["monthly_psm"].diff()
    df["d_weekly"] = df["weekly_interp"].diff()
    df["d_err"] = df["d_monthly"] - df["d_weekly"]

    wk_chg = weekly[weekly.index >= pd.Timestamp(START + "-01")].diff().abs().dropna()

    def block(d: pd.DataFrame) -> dict:
        ch = d.dropna(subset=["d_monthly"])
        same_sign = np.sign(ch["d_monthly"]) == np.sign(ch["d_weekly"])
        return {
            "months": int(len(d)),
            "mean_gap_kb": round(float(d["gap"].mean()), 1),
            "median_abs_gap_kb": round(float(d["gap"].abs().median()), 1),
            "p90_abs_gap_kb": round(float(d["gap"].abs().quantile(0.9)), 1),
            "median_abs_gap_pct": round(float(d["gap_pct"].abs().median()), 2),
            "share_monthly_above_weekly": round(float((d["gap"] > 0).mean()), 3),
            "median_abs_monthly_change_kb": round(float(ch["d_monthly"].abs().median()), 1),
            "median_abs_change_error_kb": round(float(ch["d_err"].abs().median()), 1),
            "change_error_to_change_ratio": round(
                float(ch["d_err"].abs().median() / ch["d_monthly"].abs().median()), 3
            ),
            "share_change_sign_disagrees": round(float((~same_sign).mean()), 3),
            "median_abs_gap_nearest_kb": round(float(d["gap_nearest"].abs().median()), 1),
        }

    # Out-of-sample bias correction. The PSM for month t is published about
    # two months later, so at month t only gaps through t-3 are known.
    known = df["gap"].shift(LAG)
    df["bias_est"] = known.rolling(WINDOW, min_periods=WINDOW).mean()
    df["corrected_err"] = df["monthly_psm"] - (df["weekly_interp"] + df["bias_est"])
    oos = df.dropna(subset=["corrected_err"])
    correction = {
        "lag_months": LAG,
        "window_months": WINDOW,
        "months_tested": int(len(oos)),
        "median_abs_err_raw_kb": round(float(oos["gap"].abs().median()), 1),
        "median_abs_err_corrected_kb": round(float(oos["corrected_err"].abs().median()), 1),
        "share_months_corrected_better": round(
            float((oos["corrected_err"].abs() < oos["gap"].abs()).mean()), 3
        ),
    }
    correction["error_cut_pct"] = round(
        100 * (1 - correction["median_abs_err_corrected_kb"] / correction["median_abs_err_raw_kb"]), 1
    )

    recent = df[df.index >= pd.Period(RECENT_START, "M")]
    med_wk = float(wk_chg.median())
    full = block(df)
    summary = {
        "label": label,
        "weekly_code": wcode,
        "monthly_code": mcode,
        "first_month": str(df.index.min()),
        "last_month": str(df.index.max()),
        "median_abs_weekly_change_kb": round(med_wk, 1),
        "gap_in_weeks_of_movement": round(full["median_abs_gap_kb"] / med_wk, 2),
        "full": full,
        "bias_correction": correction,
        "recent": block(recent),
    }
    out = df.copy()
    out.index = out.index.astype(str)
    out.insert(0, "product", key)
    return summary, out


def main() -> int:
    OUT.mkdir(exist_ok=True)
    summaries, frames = {}, []
    for key in PRODUCTS:
        s, df = analyze(key)
        summaries[key] = s
        frames.append(df)
    allm = pd.concat(frames)
    allm.round(2).to_csv(OUT / "monthly_gaps.csv", index_label="month")
    allm["year"] = allm.index.str[:4]
    yearly = (
        allm.groupby(["product", "year"])["gap"]
        .agg(months="size", mean_gap_kb="mean", share_monthly_above=lambda g: (g > 0).mean())
        .round(3)
        .reset_index()
    )
    yearly.to_csv(OUT / "yearly_bias.csv", index=False)
    for key in PRODUCTS:
        y = yearly[yearly["product"] == key]
        last = y.iloc[-1]
        summaries[key]["yearly"] = {
            "years": int(len(y)),
            "years_mean_gap_positive": int((y["mean_gap_kb"] > 0).sum()),
            "latest_year": str(last["year"]),
            "latest_year_months": int(last["months"]),
            "latest_year_mean_gap_kb": round(float(last["mean_gap_kb"]), 1),
            "latest_year_share_monthly_above": round(float(last["share_monthly_above"]), 3),
        }
    (OUT / "summary.json").write_text(json.dumps(summaries, indent=2) + "\n")
    for k, s in summaries.items():
        f = s["full"]
        print(
            f"{k:13s} {s['first_month']}..{s['last_month']} n={f['months']} "
            f"mean_gap={f['mean_gap_kb']:>8} med|gap|={f['median_abs_gap_kb']:>7} "
            f"({f['median_abs_gap_pct']}%) above={f['share_monthly_above_weekly']} "
            f"chg_err/chg={f['change_error_to_change_ratio']} "
            f"sign_flip={f['share_change_sign_disagrees']} weeks={s['gap_in_weeks_of_movement']} "
            f"recent_mean={s['recent']['mean_gap_kb']} recent_med={s['recent']['median_abs_gap_kb']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
