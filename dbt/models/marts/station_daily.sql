-- Punctuality per station and day. Feeds the dashboard's station view.

select
    station_name,
    state,
    service_date,
    count(*) as stops,
    count(*) filter (where is_canceled) as canceled_stops,
    count(*) filter (where is_canceled)::numeric / count(*) as cancel_rate,
    -- DB's definition: share of trains that ran and were less than 6 minutes late.
    avg(case when is_late then 0 else 1 end) filter (where not is_canceled) as punctuality,
    round(avg(delay_min), 2) as avg_delay_min,
    percentile_cont(0.9) within group (order by delay_min) as p90_delay_min
from {{ ref('fct_stops') }}
group by station_name, state, service_date
