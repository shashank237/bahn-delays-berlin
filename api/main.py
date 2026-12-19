"""A small API that serves the delay model.

Run locally:   uvicorn api.main:app --reload
Then open:     http://localhost:8000/docs  (interactive docs made by FastAPI)
"""
import json
import os
from datetime import datetime
from pathlib import Path

import joblib
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ml.features import build_row, to_frame

MODEL_DIR = Path(os.getenv("MODEL_DIR", "ml/artifacts"))

app = FastAPI(
    title="Bahn delays Berlin",
    description="Predicts the chance that a train stop in Berlin or Brandenburg is 6+ minutes late.",
    version="0.1.0",
)

_model = None
_metrics = None


def get_model():
    """Load the model on first use, so the API can start before a model exists."""
    global _model, _metrics
    if _model is None:
        path = MODEL_DIR / "model.joblib"
        if not path.exists():
            raise HTTPException(status_code=503, detail="No model yet. Run: python -m ml.train")
        _model = joblib.load(path)
        metrics_path = MODEL_DIR / "metrics.json"
        _metrics = json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
    return _model


class StopRequest(BaseModel):
    station_name: str = Field(examples=["Potsdam Hbf"])
    train_type: str = Field(examples=["RE"], description="ICE, IC, RE, RB, S, ...")
    line: str | None = Field(default=None, examples=["RE1"], description="Line number, empty for ICE/IC")
    planned_time: datetime = Field(examples=["2026-12-21T08:12:00"])
    stop_number: int = Field(default=1, ge=1, description="Position of this stop in the train's run")


class Prediction(BaseModel):
    late_probability: float
    late_threshold_min: int = 6
    model_trained_at: str | None = None


@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": (MODEL_DIR / "model.joblib").exists()}


@app.post("/predict", response_model=Prediction)
def predict(stop: StopRequest):
    model = get_model()
    row = build_row(stop.station_name, stop.train_type, stop.planned_time, stop.line, stop.stop_number)
    probability = float(model.predict_proba(to_frame([row]))[0, 1])
    return Prediction(late_probability=round(probability, 4), model_trained_at=_metrics.get("trained_at"))


@app.get("/model")
def model_info():
    get_model()
    return _metrics
