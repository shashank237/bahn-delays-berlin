from datetime import datetime

from ml.features import FEATURES, build_row, service_category, to_frame


def test_service_category():
    assert service_category("ICE") == "long_distance"
    assert service_category("s") == "s_bahn"
    assert service_category("RE") == "regional"


def test_build_row_uses_train_type_when_no_line():
    row = build_row("Berlin Hauptbahnhof", "ice", datetime(2026, 12, 19, 8, 30))
    assert row["line_label"] == "ICE"
    assert row["day_of_week"] == 6          # Saturday
    assert row["is_weekend"] == 1
    assert row["hour_of_day"] == 8


def test_to_frame_has_feature_columns_in_order():
    row = build_row("Potsdam Hbf", "RE", datetime(2026, 12, 21, 17, 5), line="RE1", stop_number=7)
    df = to_frame([row])
    assert list(df.columns) == FEATURES
    assert df.loc[0, "stop_number"] == 7
