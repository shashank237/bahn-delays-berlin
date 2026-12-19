"""API tests with a tiny model trained on made-up data, so no database is needed."""
import importlib
from datetime import datetime, timedelta

import joblib
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ml.features import FEATURES, build_row, to_frame
from ml.train import build_model


@pytest.fixture()
def client(tmp_path, monkeypatch):
    rows, labels = [], []
    for i in range(400):
        t = datetime(2026, 1, 1) + timedelta(hours=i)
        rows.append(build_row("Potsdam Hbf", "RE" if i % 2 else "S", t, "RE1" if i % 2 else "S7", i % 10 + 1))
        labels.append(int(t.hour in (7, 8, 17)))
    model = build_model().fit(to_frame(rows)[FEATURES], pd.Series(labels))
    joblib.dump(model, tmp_path / "model.joblib")

    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    import api.main
    importlib.reload(api.main)
    return TestClient(api.main.app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "model_loaded": True}


def test_predict_returns_probability(client):
    r = client.post("/predict", json={
        "station_name": "Potsdam Hbf", "train_type": "RE", "line": "RE1",
        "planned_time": "2026-12-21T08:12:00", "stop_number": 3,
    })
    assert r.status_code == 200
    assert 0 <= r.json()["late_probability"] <= 1


def test_predict_rejects_bad_input(client):
    r = client.post("/predict", json={"station_name": "Potsdam Hbf", "train_type": "RE",
                                      "planned_time": "not a date"})
    assert r.status_code == 422


def test_unknown_station_still_works(client):
    r = client.post("/predict", json={"station_name": "Nowhere", "train_type": "ICE",
                                      "planned_time": "2026-12-21T12:00:00"})
    assert r.status_code == 200
