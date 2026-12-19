-- The main fact table: every train stop at our 34 Berlin and Brandenburg stations,
-- with the station name, state and time attributes the dashboard and model need.

with stops as (

    select * from {{ ref('stg_stops') }}

),

stations as (

    select * from {{ ref('stations') }}

)

select
    stops.stop_id,
    stops.ride_id,
    stops.stop_number,
    stations.station_name,
    stations.state,
    stops.eva,
    stops.train_type,
    stops.train_number,
    stops.line_label,
    stops.service_category,
    stops.destination,
    stops.planned_time,
    stops.planned_time::date as service_date,
    extract(hour from stops.planned_time)::int as hour_of_day,
    extract(isodow from stops.planned_time)::int as day_of_week,       -- 1 = Monday, 7 = Sunday
    extract(isodow from stops.planned_time) >= 6 as is_weekend,
    stops.is_canceled,
    stops.is_additional_stop,
    stops.is_replacement_train,
    -- Delays only make sense for trains that ran.
    case when not stops.is_canceled then round(stops.delay_min::numeric, 1) end as delay_min,
    case
        when stops.is_canceled then null
        when stops.delay_min >= {{ var('late_threshold_min') }} then true
        else false
    end as is_late
from stops
inner join stations on stops.eva = stations.eva
-- Replacement buses run on roads with different timetables, so they are left out of train punctuality.
where stops.service_category != 'replacement_bus'
