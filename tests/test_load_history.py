from datetime import date

from ingest.load_history import last_months, read_month, station_evas


def test_last_months_crosses_year_boundary():
    assert last_months(3, today=date(2027, 2, 10)) == ["2026-11", "2026-12", "2027-01"]


def test_station_evas_keep_leading_zero():
    evas = station_evas()
    assert "08011160" in evas          # Berlin Hauptbahnhof
    assert all(e.startswith("0") for e in evas)


def test_read_month_filters_to_our_stations(tmp_path):
    import pandas as pd

    from ingest.db import RAW_COLUMNS

    cols = [name for name, _ in RAW_COLUMNS if name != "source_month"]
    df = pd.DataFrame([{c: None for c in cols} | {"id": "a", "eva": "08011160"},
                       {c: None for c in cols} | {"id": "b", "eva": "08000105"}])  # Frankfurt (Main) Hbf
    path = tmp_path / "m.parquet"
    df.to_parquet(path)
    rows = read_month(str(path), ["08011160"], "2026-11")
    assert len(rows) == 1 and rows[0][0] == "a" and rows[0][-1] == "2026-11"
