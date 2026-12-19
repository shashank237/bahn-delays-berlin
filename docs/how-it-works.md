# How it works (walkthrough and interview notes)

A guide to every part of the project, in the order the data flows. Each section ends with
questions an interviewer might ask and short answers.

## 1. Getting the data (`ingest/load_history.py`)

Deutsche Bahn's Timetables API only returns the current day, so for history we use the
public piebro/deutsche-bahn-data dataset, which has called that API every hour since 2024
and saves one parquet file per month for all of Germany.

The file for one month is large, but parquet stores data by column and in blocks with
min/max statistics. DuckDB reads the file over HTTPS and fetches only the columns and
blocks it needs, so filtering to our 55 station numbers downloads a fraction of it.

Rows go into one table, `raw.stops`, with a `source_month` column. Loading a month first
deletes that month and then inserts it with `COPY` (fast bulk insert), in one transaction.
So running the loader twice never creates duplicates. This is called an **idempotent** load.

- *Why not load all of Germany?* We don't need it, and the database stays small enough for a laptop.
- *Why keep the raw table unchanged?* So we can always rebuild everything downstream if a cleaning rule was wrong.

## 2. Cleaning and modelling with dbt (`dbt/`)

dbt runs SQL `select` statements in the right order and saves the results as views or tables.
`ref()` tells dbt which model depends on which, so it knows the order and draws a lineage graph
(`dbt docs generate && dbt docs serve`).

- **staging** (`stg_stops`): technical cleaning only. Removes duplicates (a train crossing midnight
  at the end of a month is in two files, `distinct on (id)` keeps the newest), computes delays in
  minutes, and groups train types.
  It also keeps each stop only in the month it was planned for. The monthly files are cut by
  *actual* time, so the June file holds a few stops planned for 31 May that ran after midnight,
  and those are only the late ones. Without this rule May showed 30% punctuality. A good example
  of a data quality problem you only find by looking at the numbers.
- Replacement buses (`train_type = 'BUS'`) are left out of `fct_stops`: they are not trains and
  have their own timetables.
- **marts**: business tables. `fct_stops` is the fact table (one row per stop). `station_daily` and
  `line_hourly` are aggregates for the dashboard. `ml_training_stops` is the model input.
- **seed** (`stations.csv`): a small CSV that dbt loads as a table. It is our list of stations.
- **tests**: generic tests in YAML (unique, not_null, relationships, accepted_values, plus two
  written in `macros/tests.sql`) and one singular test in `tests/` written as SQL that must return no rows.

- *Why dbt and not pandas?* SQL in the database scales better, the models are versioned and tested,
  and analysts can read them. It is also what most data teams use.
- *What is the difference between a view and a table here?* Staging is a view (always fresh, cheap),
  marts are tables (fast for the dashboard).
- *How is punctuality defined?* DB's definition: less than 6 minutes late. Canceled stops are excluded
  from punctuality and reported as their own rate.

## 3. Dashboard (`dashboard/app.py`)

Streamlit turns a Python script into a web app. Every chart runs a SQL query on the marts. Results
are cached for 10 minutes with `st.cache_data`. Queries use parameters (`%s`), never string
formatting, so user input can't change the SQL.

## 4. The model (`ml/features.py`, `ml/train.py`)

- **Question:** will a stop be 6+ minutes late?
- **Features** are only things known before the train arrives (station, line, hour, weekday, ...).
  Using the actual delay of earlier stops of the same train would be useful but needs live data,
  which is a next step.
- **Time-based split:** train on earlier days, test on the last 20% of days. This is how the model
  would be used in reality (predicting the future), and it avoids leakage between related stops on
  the same day.
- **Baseline:** the late rate of the same line at the same hour. If the model can't beat this, it's
  not worth deploying.
- **Model:** `HistGradientBoostingClassifier` handles categories natively and is fast on millions of rows.
- **Metrics:** ROC AUC says how well the model ranks late vs on-time stops. Brier score and log loss say
  whether the probabilities themselves are right, which matters because the API returns a probability.
  Late stops are a minority, so accuracy alone would be misleading.

`ml/features.py` is used by both training and the API, so the features are always built the same way.
That avoids training/serving skew.

## 5. Serving (`api/main.py`)

FastAPI with Pydantic models validates every request (wrong types get a 422 error with an explanation)
and creates interactive docs at `/docs`. The model is loaded once on the first request. `/health`
is for monitoring, `/model` returns the test metrics of the model that is being served.

## 6. Docker and CI

- One `Dockerfile` for all Python parts, and `docker-compose.yml` for PostgreSQL, the API, the dashboard
  and a `jobs` container for one-off commands. The `Makefile` wraps the commands.
- GitHub Actions runs on every push: lint (ruff) and unit tests (pytest), then a full pipeline run
  with a PostgreSQL service container on synthetic data: load, `dbt build`, train, call the API.
- The synthetic data (`scripts/make_sample_data.py`) is only for tests and demos. It has the same
  columns as the real data, so CI tests the real code without downloading anything.
