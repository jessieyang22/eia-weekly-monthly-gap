"""Fails if any headline number in README.md differs from results/."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()
S = json.loads((ROOT / "results" / "summary.json").read_text())
Y = pd.read_csv(ROOT / "results" / "yearly_bias.csv", dtype={"year": str})


def mb(kb, nd=1):
    return f"{kb / 1000:.{nd}f}"


def pct(share):
    return f"{100 * share:.1f}%"


def expected():
    out = []
    table = {
        "gasoline": "Gasoline",
        "distillate": "Distillate",
        "crude_ex_spr": "Crude excl. SPR",
        "spr_control": "SPR (control)",
    }
    for key, name in table.items():
        f, y = S[key]["full"], S[key]["yearly"]
        nd = 3 if key == "spr_control" else 1
        row = (
            f"| {name} | {f['months']} | {mb(f['mean_gap_kb'], nd)} | "
            f"{mb(f['median_abs_gap_kb'], nd)} | {pct(f['share_monthly_above_weekly'])} | "
            f"{y['years_mean_gap_positive']} of {y['years']} |"
        )
        out.append(row)
    c, g, d = S["crude_ex_spr"], S["gasoline"], S["distillate"]
    out += [
        f"gasoline stocks sat below the monthly count in {pct(g['full']['share_monthly_above_weekly'])}",
        f"distillate in {pct(d['full']['share_monthly_above_weekly'])}",
        f"in {c['yearly']['latest_year']} the weekly number sat {mb(-c['yearly']['latest_year_mean_gap_kb'])} million barrels above",
        f"only {pct(c['yearly']['latest_year_share_monthly_above'])} of {c['yearly']['latest_year']} months",
        f"({mb(c['full']['median_abs_gap_kb'])} million barrels, {c['full']['median_abs_gap_pct']}% of stocks) equals {c['gap_in_weeks_of_movement']} weeks",
        f"For distillate it is {d['gap_in_weeks_of_movement']} weeks",
        f"is {pct(d['full']['change_error_to_change_ratio'])} of the median monthly change",
        f"wrong in {pct(d['full']['share_change_sign_disagrees'])} of months",
        f"that error is {pct(g['full']['change_error_to_change_ratio'])} and the direction is wrong in {pct(g['full']['share_change_sign_disagrees'])}",
        f"({g['bias_correction']['months_tested']} months tested)",
        f"cuts the median absolute miss by {g['bias_correction']['error_cut_pct']}% for gasoline and {d['bias_correction']['error_cut_pct']}% for distillate, and by {c['bias_correction']['error_cut_pct']}% for crude",
        f"(median miss {S['spr_control']['bias_correction']['median_abs_err_raw_kb']} thousand barrels raw vs {S['spr_control']['bias_correction']['median_abs_err_corrected_kb']} corrected)",
        f"SPR control (median gap {mb(S['spr_control']['full']['median_abs_gap_kb'], 3)} million barrels)",
        f"through September 2026 ({c['full']['months']} months",
    ]
    return out


def test_readme_numbers_match_results():
    missing = [s for s in expected() if s not in README]
    assert not missing, "README out of sync with results:\n" + "\n".join(missing)


def test_crude_flip_claims_match_yearly_file():
    c = Y[Y["product"] == "crude_ex_spr"].set_index("year")["mean_gap_kb"]
    assert (c.loc["2012":"2021"] > 0).all()
    assert (c.loc["2022":] < 0).all()
    assert "From 2012 through 2021" in README and "Since 2022" in README
    assert S["crude_ex_spr"]["last_month"] == "2026-09"
