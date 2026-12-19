# Shortcuts. Everything runs inside Docker, so you only need Docker Desktop.
RUN = docker compose run --rm jobs

.PHONY: up down sample history transform train pipeline test logs

up:            ## start database, API and dashboard
	test -f .env || cp .env.example .env
	docker compose up -d --build db api dashboard

down:
	docker compose down

sample:        ## try everything with a small synthetic month (no download)
	$(RUN) python scripts/make_sample_data.py --out data/sample/sample.parquet
	$(RUN) python -m ingest.load_history --file data/sample/sample.parquet --month 2026-01

history:       ## load the last 6 real months from the public dataset
	$(RUN) python -m ingest.load_history --last 6 --replace-all

transform:     ## dbt: build models and run all data tests
	$(RUN) dbt build --project-dir dbt

train:         ## train the model and restart the API so it loads it
	$(RUN) python -m ml.train
	docker compose restart api

pipeline: transform train

test:
	$(RUN) python -m pytest -q

logs:
	docker compose logs -f api dashboard
