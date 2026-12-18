import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import reconcile as r  # noqa: E402


def test_interpolation_hits_midpoint():
    w = pd.Series([100.0, 200.0], index=pd.to_datetime(["2024-01-26", "2024-02-02"]))
    me = pd.DatetimeIndex(["2024-01-31", "2024-03-31"])
    out = r.weekly_at_month_end(w, me)
    assert list(out.index) == [pd.Timestamp("2024-01-31")]  # March is outside the range
    assert np.isclose(out.iloc[0], 100 + 100 * 5 / 7)


def test_spr_control_gap_is_tiny():
    s, _ = r.analyze("spr_control")
    assert s["full"]["median_abs_gap_pct"] < 0.05


def test_month_coverage_and_raw_codes():
    for key, (w, m, _) in r.PRODUCTS.items():
        assert (r.RAW / f"{w}.xls").exists() and (r.RAW / f"{m}.xls").exists()
        s, df = r.analyze(key)
        assert s["full"]["months"] == 261
        assert df["gap"].notna().all()


def test_bias_correction_uses_only_past_gaps():
    s, df = r.analyze("gasoline")
    first = df["bias_est"].first_valid_index()
    # 12-month window plus a 3-month lag means the first estimate is month 15
    assert list(df.index).index(first) == r.WINDOW + r.LAG - 1
