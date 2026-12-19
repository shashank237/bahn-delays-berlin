"""Train a model that predicts whether a stop will be 6 or more minutes late.

Steps:
1. Read marts.ml_training_stops from PostgreSQL (built by dbt).
2. Split by time: the last 20% of days is the test set. A random split would let the
   model "see the future" (e.g. a storm day would be in both sets).
3. Baseline: the historical late rate of the same line at the same hour.
   A model is only worth serving if it beats this simple lookup table.
4. Model: gradient-boosted trees (scikit-learn HistGradientBoostingClassifier).
5. Save the model and its test metrics.

Usage:
    python -m ml.train
    python -m ml.train --out ml/artifacts
"""
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

from ingest.db import connect
from ml.features import CATEGORICAL, FEATURES, NUMERIC

QUERY = "select * from marts.ml_training_stops order by planned_time"


def load_data():
    with connect() as conn, conn.cursor() as cur:
        cur.execute(QUERY)
        columns = [c.name for c in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=columns)
    df["planned_time"] = pd.to_datetime(df["planned_time"])
    return df


def time_split(df, test_share=0.2):
    days = np.sort(df["planned_time"].dt.normalize().unique())
    cutoff = days[int(len(days) * (1 - test_share))]
    train = df[df["planned_time"] < cutoff]
    test = df[df["planned_time"] >= cutoff]
    return train, test, pd.Timestamp(cutoff)


class LineHourBaseline:
    """Predicts the late rate seen in training for the same line and hour."""

    def fit(self, df):
        self.global_rate = df["is_late"].mean()
        self.rates = df.groupby(["line_label", "hour_of_day"])["is_late"].mean()
        return self

    def predict_proba(self, df):
        keys = pd.MultiIndex.from_frame(df[["line_label", "hour_of_day"]])
        return self.rates.reindex(keys).fillna(self.global_rate).to_numpy()


def build_model():
    encode = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1,
                                encoded_missing_value=-1), CATEGORICAL)],
        remainder="passthrough",
    )
    model = HistGradientBoostingClassifier(
        categorical_features=list(range(len(CATEGORICAL))),  # first columns after encoding
        max_iter=300,
        learning_rate=0.08,
        early_stopping=True,
        random_state=0,
    )
    return Pipeline([("encode", encode), ("model", model)])


def scores(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return {
        "roc_auc": round(roc_auc_score(y, p), 4),
        "average_precision": round(average_precision_score(y, p), 4),
        "brier": round(brier_score_loss(y, p), 4),
        "log_loss": round(log_loss(y, p), 4),
    }


def train(df):
    df = df.copy()
    df["is_late"] = df["is_late"].astype(int)
    df["is_weekend"] = df["is_weekend"].astype(int)
    for col in CATEGORICAL:
        df[col] = df[col].astype(str)

    train_df, test_df, cutoff = time_split(df)
    baseline = LineHourBaseline().fit(train_df)
    model = build_model().fit(train_df[FEATURES], train_df["is_late"])

    y = test_df["is_late"]
    metrics = {
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "train_rows": len(train_df),
        "test_rows": len(test_df),
        "train_period": [str(train_df["planned_time"].min()), str(cutoff)],
        "test_period": [str(cutoff), str(test_df["planned_time"].max())],
        "late_rate_test": round(float(y.mean()), 4),
        "baseline_line_hour": scores(y, baseline.predict_proba(test_df)),
        "model": scores(y, model.predict_proba(test_df[FEATURES])[:, 1]),
        "features": FEATURES,
        "numeric_features": NUMERIC,
    }
    return model, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="ml/artifacts")
    args = parser.parse_args()

    df = load_data()
    print(f"loaded {len(df):,} stops")
    model, metrics = train(df)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out / "model.joblib")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps({k: metrics[k] for k in ("baseline_line_hour", "model")}, indent=2))


if __name__ == "__main__":
    main()
