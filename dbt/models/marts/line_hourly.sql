-- Punctuality per line and hour of the day, split into weekdays and weekends.
-- Shows when each line is most likely to be late.

select
    line_label,
    service_category,
    is_weekend,
    hour_of_day,
    count(*) as stops,
    count(*) filter (where is_canceled)::numeric / count(*) as cancel_rate,
    avg(case when is_late then 0 else 1 end) filter (where not is_canceled) as punctuality,
    round(avg(delay_min), 2) as avg_delay_min
from {{ ref('fct_stops') }}
group by line_label, service_category, is_weekend, hour_of_day
