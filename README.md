# Deutsche Bahn delays in Berlin and Brandenburg

An end-to-end data project on train punctuality at 34 stations in Berlin and Brandenburg:
public data is loaded into **PostgreSQL**, cleaned and modelled with **dbt**, shown in a
**Streamlit** dashboard, and used to train a model that predicts whether a train will be
late. The model is served by a **FastAPI** service. Everything runs with one command in
**Docker**, and **GitHub Actions** tests the whole pipeline on every push.

```
 public DB data          PostgreSQL                         dashboard (Streamlit)
 (monthly parquet) ──►  raw.stops ──► dbt ──► marts.* ──┬──► punctuality by station, line, hour
  ingest/                             staging, marts,   │
  load_history.py                     22 data tests     └──► ml/train.py ──► model ──► FastAPI /predict
```

## The questions

1. How punctual are trains at the main Berlin and Brandenburg stations, and how does that change by day?
2. Which lines and hours are worst? Is rush hour really worse, and are weekends better?
3. Given a station, train type, line and planned time, what is the chance the train is 6+ minutes late?
   Can a model beat a simple lookup table of past late rates?

"Late" uses Deutsche Bahn's own definition: a stop is punctual if the train is less than
6 minutes late. Canceled stops are counted separately and left out of delay numbers.

## Results

_To be filled in after the first run on real data (6 months, Jun to Nov 2026)._

| | ROC AUC | Brier score |
|---|---|---|
| Baseline: late rate of the same line at the same hour | | |
| Gradient-boosted trees | | |

## Data

- **Source:** [piebro/deutsche-bahn-data](https://huggingface.co/datasets/piebro/deutsche-bahn-data),
  which collects Deutsche Bahn's official Timetables API every hour for all German stations and
  publishes one parquet file per month. Data licence: CC BY 4.0, Deutsche Bahn.
- **Stations:** 15 in Berlin and 19 in Brandenburg, listed in [`dbt/seeds/stations.csv`](dbt/seeds/stations.csv)
  (55 station numbers, because some stations have separate numbers for S-Bahn and mainline platforms).
- **Loading:** [`ingest/load_history.py`](ingest/load_history.py) uses DuckDB to read each monthly
  file over HTTPS and keeps only our stations, so it downloads only a small part of each file.
  Loading a month replaces that month, so the loader is safe to run again.
- **Known gaps:** the source has a few missing hours (for example about 100 hours in July 2026), noted in its README.

## How the data is modelled (dbt)

| Layer | Model | What it does |
|---|---|---|
| source | `raw.stops` | rows exactly as loaded |
| seed | `ref.stations` | our 34 stations, their station numbers and state |
| staging | `stg_stops` | removes duplicate stops between monthly files, computes arrival and departure delay in minutes, groups train types into long-distance, regional and S-Bahn |
| marts | `fct_stops` | one row per stop with station, state, hour, weekday, `is_late` |
| marts | `station_daily` | stops, cancellations, punctuality, average and 90th-percentile delay per station and day |
| marts | `line_hourly` | punctuality per line and hour, weekdays vs weekends |
| marts | `ml_training_stops` | model features, using only what is known before the train arrives |

Data tests check unique and not-null keys, that every station number is in the station list,
allowed values, that punctuality is between 0 and 1, and that almost no delays are impossible
(more than 10 minutes early or 12 hours late).

## The model

- **Target:** will this stop be 6+ minutes late? (yes/no)
- **Features:** station, train type, line, train category, position of the stop in the train's run,
  hour, weekday, weekend, month. No feature uses information from after the planned time.
- **Split by time:** the last 20% of days is the test set. A random split would put stops of the same
  storm or strike day in both sets and make the model look better than it is.
- **Baseline first:** the late rate of the same line at the same hour in the training data. The model
  ([`ml/train.py`](ml/train.py), scikit-learn `HistGradientBoostingClassifier`) has to beat it.
- **Metrics:** ROC AUC (ranking), Brier score and log loss (are the probabilities right), average precision.

## Run it yourself

You need Docker Desktop and `make`.

```bash
cp .env.example .env
make up          # PostgreSQL, API on :8000, dashboard on :8501
make sample      # a small synthetic month, to try everything in two minutes
make history     # or: the last 6 real months (a few minutes, needs internet)
make pipeline    # dbt build + train the model
```

Then open the dashboard at http://localhost:8501 and the API docs at http://localhost:8000/docs.

Example request:

```bash
curl -X POST localhost:8000/predict -H 'content-type: application/json' \
  -d '{"station_name": "Potsdam Hbf", "train_type": "RE", "line": "RE1", "planned_time": "2026-12-21T08:12:00"}'
```

Without Docker: `pip install -r requirements-dev.txt`, start any PostgreSQL 16, and run the same
commands as in the [Makefile](Makefile) directly.

## Tests

- `pytest` covers the loader, the features, the baseline, the time split and the API.
- GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs lint and unit tests, then
  starts PostgreSQL, loads a synthetic month, runs `dbt build` with all data tests, trains the model
  and calls the API.

## Repo layout

```
ingest/      load the monthly data into PostgreSQL
dbt/         dbt project: seeds (stations), staging and mart models, data tests
ml/          features and training
api/         FastAPI service
dashboard/   Streamlit app
scripts/     synthetic sample data for tests and demos
tests/       pytest
```

## Limitations and next steps

- Uses past data only. Next step: my own hourly collector from DB's Timetables API (free key) in GitHub Actions.
- No weather, construction work or strike data yet, which explain many big delays.
- Only arrival lateness is predicted. Predicting delay minutes or cancellations would be a natural extension.

Data: Deutsche Bahn, via piebro/deutsche-bahn-data, licensed CC BY 4.0. Not affiliated with Deutsche Bahn.
