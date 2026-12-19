"""Streamlit dashboard on top of the dbt marts.

Run locally:  streamlit run dashboard/app.py
"""
import os
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))
from ingest.db import connect  # noqa: E402

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="Bahn delays Berlin", layout="wide")
STATE_COLORS = {"Berlin": "#1f5fbf", "Brandenburg": "#e07b39"}


@st.cache_data(ttl=600)
def query(sql, params=None):
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


st.title("Deutsche Bahn delays in Berlin and Brandenburg")
st.caption("Punctual = less than 6 minutes late (DB's own definition). Canceled stops are counted separately. "
           "Data: Deutsche Bahn Timetables API via piebro/deutsche-bahn-data (CC BY 4.0).")

period = query("select min(service_date) as first, max(service_date) as last from marts.station_daily")
first, last = period.loc[0, "first"], period.loc[0, "last"]
picked = st.sidebar.date_input("Period", value=(first, last), min_value=first, max_value=last)
start, end = (picked[0], picked[-1]) if isinstance(picked, (list, tuple)) and picked else (first, last)
states = st.sidebar.multiselect("State", ["Berlin", "Brandenburg"], default=["Berlin", "Brandenburg"])
categories = st.sidebar.multiselect("Train category", ["long_distance", "regional", "s_bahn"],
                                    default=["long_distance", "regional", "s_bahn"])

# --- Headline numbers -------------------------------------------------------
kpi = query("""
    select count(*) as stops,
           avg(case when is_late then 0 else 1 end) filter (where not is_canceled) as punctuality,
           avg(is_canceled::int) as cancel_rate,
           avg(delay_min) as avg_delay
    from marts.fct_stops
    where service_date between %s and %s and state = any(%s) and service_category = any(%s)
""", (start, end, states, categories))
c1, c2, c3, c4 = st.columns(4)
c1.metric("Stops", f"{int(kpi.stops[0]):,}")
c2.metric("Punctuality", f"{kpi.punctuality[0]:.1%}" if kpi.stops[0] else "n/a")
c3.metric("Canceled", f"{kpi.cancel_rate[0]:.1%}" if kpi.stops[0] else "n/a")
c4.metric("Average delay", f"{kpi.avg_delay[0]:.1f} min" if kpi.stops[0] else "n/a")

# --- Stations ---------------------------------------------------------------
st.subheader("Punctuality by station")
stations = query("""
    select station_name, state,
           avg(case when is_late then 0 else 1 end) filter (where not is_canceled) as punctuality,
           count(*) as stops
    from marts.fct_stops
    where service_date between %s and %s and state = any(%s) and service_category = any(%s)
    group by station_name, state
    order by punctuality
""", (start, end, states, categories))
fig = px.bar(stations, x="punctuality", y="station_name", color="state", orientation="h",
             color_discrete_map=STATE_COLORS,
             hover_data=["stops"], height=max(400, 22 * len(stations)))
lowest = stations.punctuality.min() if len(stations) else 0
fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, xaxis_title="Share of stops less than 6 min late",
                  xaxis_range=[max(0, float(lowest) - 0.05), 1], yaxis_categoryorder="total ascending")
st.plotly_chart(fig, width="stretch")

# --- Trend ------------------------------------------------------------------
st.subheader("Daily punctuality")
daily = query("""
    select service_date, state,
           avg(case when is_late then 0 else 1 end) filter (where not is_canceled) as punctuality
    from marts.fct_stops
    where service_date between %s and %s and state = any(%s) and service_category = any(%s)
    group by service_date, state order by service_date
""", (start, end, states, categories))
fig = px.line(daily, x="service_date", y="punctuality", color="state", color_discrete_map=STATE_COLORS)
fig.update_layout(yaxis_tickformat=".0%", xaxis_title=None)
st.plotly_chart(fig, width="stretch")

# --- Hour of day ------------------------------------------------------------
st.subheader("When are trains late? Punctuality by hour")
lines = query("""select line_label from marts.line_hourly where service_category = any(%s)
                 group by line_label order by sum(stops) desc""", (categories,))
chosen = st.multiselect("Lines (busiest first)", lines.line_label.tolist(), default=lines.line_label.tolist()[:4])
hourly = query("""
    select line_label, hour_of_day, is_weekend, punctuality, stops
    from marts.line_hourly where line_label = any(%s) order by hour_of_day
""", (chosen,))
hourly["day type"] = hourly.is_weekend.map({True: "weekend", False: "weekday"})
fig = px.line(hourly, x="hour_of_day", y="punctuality", color="line_label", line_dash="day type", markers=True)
fig.update_layout(yaxis_tickformat=".0%", xaxis_title="Hour of planned arrival")
st.plotly_chart(fig, width="stretch")

# --- Model ------------------------------------------------------------------
st.subheader("Will my train be late? (model served by the FastAPI service)")
with st.form("predict"):
    a, b, c, d = st.columns(4)
    station = a.selectbox("Station", query("select distinct station_name from ref.stations order by 1").station_name)
    train_type = b.selectbox("Train type", ["RE", "RB", "S", "ICE", "IC"])
    line = c.text_input("Line (empty for ICE/IC)", "RE1")
    when = d.time_input("Planned time")
    day = st.date_input("Date")
    if st.form_submit_button("Predict"):
        payload = {"station_name": station, "train_type": train_type, "line": line or None,
                   "planned_time": f"{day}T{when}"}
        try:
            r = requests.post(f"{API_URL}/predict", json=payload, timeout=10)
            r.raise_for_status()
            st.metric("Chance of 6+ minutes delay", f"{r.json()['late_probability']:.0%}")
        except requests.RequestException as error:
            st.error(f"API not reachable at {API_URL}: {error}")
