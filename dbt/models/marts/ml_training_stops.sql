-- Training data for the delay model: one row per stop that ran.
-- Only columns that are known *before* the train arrives are used as features,
-- otherwise the model would be cheating (data leakage).

select
    stop_id,
    planned_time,
    station_name,
    train_type,
    line_label,
    service_category,
    stop_number,
    hour_of_day,
    day_of_week,
    is_weekend,
    extract(month from planned_time)::int as month,
    is_late,
    delay_min
from {{ ref('fct_stops') }}
where not is_canceled
  and delay_min is not null
  and not is_additional_stop
