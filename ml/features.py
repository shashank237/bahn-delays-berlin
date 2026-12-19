"""Features for the delay model. Shared by training (ml/train.py) and the API (api/main.py),
so both always build exactly the same inputs."""
from datetime import datetime

import pandas as pd

CATEGORICAL = ["station_name", "train_type", "line_label", "service_category"]
NUMERIC = ["stop_number", "hour_of_day", "day_of_week", "is_weekend", "month"]
FEATURES = CATEGORICAL + NUMERIC

LONG_DISTANCE = {"ICE", "IC", "EC", "ECE", "EN", "NJ", "RJ", "RJX", "FLX", "TGV", "ES"}


def service_category(train_type):
    train_type = train_type.upper()
    if train_type in LONG_DISTANCE:
        return "long_distance"
    if train_type == "S":
        return "s_bahn"
    return "regional"


def build_row(station_name, train_type, planned_time: datetime, line=None, stop_number=1):
    """Turn one request ("RE1 at Potsdam Hbf, Monday 08:12") into a feature row.
    Uses the same rules as the dbt models (stg_stops.sql and fct_stops.sql)."""
    train_type = train_type.upper()
    return {
        "station_name": station_name,
        "train_type": train_type,
        "line_label": line or train_type,
        "service_category": service_category(train_type),
        "stop_number": stop_number,
        "hour_of_day": planned_time.hour,
        "day_of_week": planned_time.isoweekday(),
        "is_weekend": int(planned_time.isoweekday() >= 6),
        "month": planned_time.month,
    }


def to_frame(rows):
    df = pd.DataFrame(rows)
    df["is_weekend"] = df["is_weekend"].astype(int)
    for col in CATEGORICAL:
        df[col] = df[col].astype(str)
    return df[FEATURES]
