import pandas as pd

from ml.train import LineHourBaseline, time_split


def make_df():
    times = pd.date_range("2026-01-01", periods=10, freq="D")
    return pd.DataFrame({
        "planned_time": times,
        "line_label": ["RE1"] * 5 + ["S7"] * 5,
        "hour_of_day": [8] * 10,
        "is_late": [1, 1, 0, 1, 0, 0, 0, 0, 0, 1],
    })


def test_time_split_puts_latest_days_in_test():
    train, test, _ = time_split(make_df(), test_share=0.2)
    assert train["planned_time"].max() < test["planned_time"].min()
    assert len(test) == 2


def test_baseline_uses_line_hour_rate_and_global_fallback():
    df = make_df()
    baseline = LineHourBaseline().fit(df)
    query = pd.DataFrame({"line_label": ["RE1", "RB99"], "hour_of_day": [8, 8]})
    p = baseline.predict_proba(query)
    assert p[0] == 0.6                      # 3 of 5 RE1 stops late
    assert p[1] == df["is_late"].mean()     # unknown line -> overall rate
