"""Small helpers to connect to PostgreSQL and create the raw table.

Connection settings come from environment variables (see .env.example), so the
same code works on your laptop, in Docker Compose and in GitHub Actions.
"""
import os

import psycopg

RAW_COLUMNS = [
    # (column name, PostgreSQL type)
    ("id", "text"),                      # unique id of one train stop at one station
    ("eva", "text"),                     # station number
    ("station_name", "text"),
    ("train_type", "text"),              # ICE, IC, RE, RB, S, ...
    ("train_number", "text"),
    ("line_number", "text"),             # RE1, RB23, S7 ... (null for ICE/IC)
    ("final_destination_station", "text"),
    ("train_line_ride_id", "text"),      # one train run from start to end
    ("train_line_station_num", "integer"),  # position of this stop in the run
    ("arrival_planned_time", "timestamp"),
    ("arrival_change_time", "timestamp"),
    ("departure_planned_time", "timestamp"),
    ("departure_change_time", "timestamp"),
    ("arrival_is_canceled", "boolean"),
    ("departure_is_canceled", "boolean"),
    ("is_additional_stop", "boolean"),
    ("is_replacement_train", "boolean"),
    ("source_month", "text"),            # which monthly file the row came from, e.g. 2026-11
]


def connect():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "bahn"),
        user=os.getenv("POSTGRES_USER", "bahn"),
        password=os.getenv("POSTGRES_PASSWORD", "bahn"),
    )


def create_raw_table(conn):
    cols = ",\n    ".join(f"{name} {pg_type}" for name, pg_type in RAW_COLUMNS)
    with conn.cursor() as cur:
        cur.execute("create schema if not exists raw")
        cur.execute(f"create table if not exists raw.stops (\n    {cols}\n)")
        # Lets us replace one month without touching the others.
        cur.execute("create index if not exists stops_source_month_idx on raw.stops (source_month)")
    conn.commit()


def replace_month(conn, month, rows):
    """Delete the month and insert the new rows in one transaction (safe to re-run)."""
    names = [name for name, _ in RAW_COLUMNS]
    with conn.cursor() as cur:
        cur.execute("delete from raw.stops where source_month = %s", (month,))
        with cur.copy(f"copy raw.stops ({', '.join(names)}) from stdin") as copy:
            for row in rows:
                copy.write_row(row)
    conn.commit()
