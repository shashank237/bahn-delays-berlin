"""Make a small *synthetic* month of stop data in the same format as the real dataset.

Used by the tests and CI, and to try the whole pipeline in two minutes without
downloading anything. The numbers are made up (with some realistic patterns such as
rush-hour and long-distance delays), so never report results from this file.

Usage:
    python scripts/make_sample_data.py --out data/sample/sample.parquet --days 28
"""
import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

# (train_type, line, base mean delay in minutes, trains per hour at a station)
SERVICES = [
    ("ICE", None, 6.0, 1),
    ("IC", None, 5.0, 0.5),
    ("RE", "RE1", 3.0, 2),
    ("RE", "RE7", 2.5, 1),
    ("RB", "RB23", 1.5, 1),
    ("S", "S7", 1.0, 4),
    ("S", "S1", 1.2, 4),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="data/sample/sample.parquet")
    parser.add_argument("--start", default="2026-01-05")
    parser.add_argument("--days", type=int, default=26)  # stay inside January
    parser.add_argument("--stations", type=int, default=8, help="how many stations from the seed file")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    with open(ROOT / "dbt" / "seeds" / "stations.csv", encoding="utf-8") as f:
        stations = list(csv.DictReader(f))[: args.stations]

    rows = []
    start = datetime.fromisoformat(args.start)
    for day in range(args.days):
        date = start + timedelta(days=day)
        weekend = date.weekday() >= 5
        for st in stations:
            for hour in range(5, 24):
                rush = hour in (7, 8, 16, 17, 18) and not weekend
                for train_type, line, base, per_hour in SERVICES:
                    n = int(per_hour) + (1 if rng.random() < per_hour % 1 else 0)
                    for _ in range(n):
                        minute = rng.randrange(60)
                        planned = date.replace(hour=hour, minute=minute)
                        stop_num = rng.randint(1, 20)
                        mean = base * (1.6 if rush else 1.0) * (1 + stop_num / 25)
                        delay = max(0, int(rng.expovariate(1 / mean))) if rng.random() < 0.7 else 0
                        canceled = rng.random() < 0.02
                        number = f"{rng.randint(1000, 99999)}"
                        ride = f"{rng.getrandbits(48):x}"
                        is_origin = stop_num == 1
                        arr_planned = None if is_origin else planned
                        dep_planned = planned + timedelta(minutes=1)
                        rows.append({
                            "id": f"{ride}-{planned:%y%m%d%H%M}-{stop_num}",
                            "eva": st["eva"],
                            "station_name": st["station_name"],
                            "train_type": train_type,
                            "train_number": number,
                            "line_number": line,
                            "final_destination_station": "Somewhere",
                            "train_line_ride_id": ride,
                            "train_line_station_num": stop_num,
                            "arrival_planned_time": arr_planned,
                            "arrival_change_time": None if is_origin else arr_planned + timedelta(minutes=delay),
                            "departure_planned_time": dep_planned,
                            "departure_change_time": dep_planned + timedelta(minutes=delay),
                            "arrival_is_canceled": canceled and not is_origin,
                            "departure_is_canceled": canceled,
                            "is_additional_stop": False,
                            "is_replacement_train": False,
                        })
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(out, index=False)
    print(f"wrote {len(rows):,} synthetic stops to {out}")


if __name__ == "__main__":
    main()
