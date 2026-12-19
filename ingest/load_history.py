"""Load past months of Deutsche Bahn stop data for Berlin and Brandenburg into PostgreSQL.

Source: the public dataset https://huggingface.co/datasets/piebro/deutsche-bahn-data
(CC BY 4.0, data by Deutsche Bahn). It has one parquet file per month for all of
Germany, collected from DB's official Timetables API.

We don't download whole files. DuckDB reads the parquet file over HTTPS and only
fetches the parts it needs for our ~55 station numbers, so a month takes a few
hundred MB of traffic instead of several GB.

Usage:
    python -m ingest.load_history --months 2026-06 2026-07 2026-08
    python -m ingest.load_history --last 6          # the last 6 finished months
    python -m ingest.load_history --file local.parquet --month 2026-11   # from a local file
"""
import argparse
import csv
from datetime import date
from pathlib import Path

import duckdb

from ingest.db import RAW_COLUMNS, connect, create_raw_table, replace_month

HF_URL = "https://huggingface.co/datasets/piebro/deutsche-bahn-data/resolve/main/monthly_processed_data/data-{month}.parquet"
STATIONS_CSV = Path(__file__).resolve().parent.parent / "dbt" / "seeds" / "stations.csv"


def station_evas(path=STATIONS_CSV):
    with open(path, encoding="utf-8") as f:
        return [row["eva"] for row in csv.DictReader(f)]


def last_months(n, today=None):
    """The n most recent *finished* months, oldest first, e.g. ['2026-06', ..., '2026-11']."""
    today = today or date.today()
    year, month = today.year, today.month
    months = []
    for _ in range(n):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        months.append(f"{year}-{month:02d}")
    return list(reversed(months))


def read_month(source, evas, month):
    """Return the rows for our stations as a list of tuples in RAW_COLUMNS order."""
    con = duckdb.connect()
    if source.startswith("http"):
        con.execute("install httpfs; load httpfs;")
    select = ", ".join(name for name, _ in RAW_COLUMNS if name != "source_month")
    eva_list = ", ".join(f"'{e}'" for e in evas)  # values come from our own seed file
    query = f"""
        select {select}, '{month}' as source_month
        from read_parquet('{source}')
        where eva in ({eva_list})
    """
    return con.execute(query).fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--months", nargs="+", help="months as YYYY-MM")
    group.add_argument("--last", type=int, help="load the last N finished months")
    group.add_argument("--file", help="a local parquet file in the same format (use with --month)")
    parser.add_argument("--month", help="month label for --file, e.g. 2026-11")
    args = parser.parse_args()

    evas = station_evas()
    if args.file:
        if not args.month:
            parser.error("--file needs --month")
        jobs = [(args.month, args.file)]
    else:
        months = args.months or last_months(args.last)
        jobs = [(m, HF_URL.format(month=m)) for m in months]

    with connect() as conn:
        create_raw_table(conn)
        for month, source in jobs:
            print(f"{month}: reading {source}")
            rows = read_month(source, evas, month)
            replace_month(conn, month, rows)
            print(f"{month}: loaded {len(rows):,} stops")


if __name__ == "__main__":
    main()
