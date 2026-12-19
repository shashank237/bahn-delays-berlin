-- One clean row per train stop.
-- Here we only fix types, remove duplicates and compute delays. No business logic yet.

with source as (

    select * from {{ source('raw', 'stops') }}

),

-- The same stop can appear in two monthly files when a train runs over midnight
-- at the end of a month. Keep the row from the latest file.
deduplicated as (

    select distinct on (id) *
    from source
    order by id, source_month desc

),

cleaned as (

    select
        id as stop_id,
        eva,
        train_line_ride_id as ride_id,
        train_line_station_num as stop_number,
        upper(trim(train_type)) as train_type,
        train_number,
        nullif(trim(line_number), '') as line_number,
        final_destination_station as destination,

        arrival_planned_time,
        arrival_change_time,
        departure_planned_time,
        departure_change_time,

        -- Arrival time is what passengers care about. Trains that start here have no arrival.
        coalesce(arrival_planned_time, departure_planned_time) as planned_time,

        extract(epoch from (arrival_change_time - arrival_planned_time)) / 60.0 as arrival_delay_min,
        extract(epoch from (departure_change_time - departure_planned_time)) / 60.0 as departure_delay_min,

        coalesce(arrival_is_canceled, false) as arrival_is_canceled,
        coalesce(departure_is_canceled, false) as departure_is_canceled,
        coalesce(is_additional_stop, false) as is_additional_stop,
        coalesce(is_replacement_train, false) as is_replacement_train,
        source_month

    from deduplicated

)

select
    *,
    coalesce(arrival_delay_min, departure_delay_min) as delay_min,
    (arrival_is_canceled or departure_is_canceled) as is_canceled,
    case
        when train_type in ('ICE', 'IC', 'EC', 'ECE', 'EN', 'NJ', 'RJ', 'RJX', 'FLX', 'TGV', 'ES') then 'long_distance'
        when train_type = 'S' then 's_bahn'
        when train_type = 'BUS' then 'replacement_bus'   -- buses that replace trains during construction work
        else 'regional'
    end as service_category,
    -- Long-distance trains have no line number, so we group them by train type.
    coalesce(line_number, train_type) as line_label
from cleaned
where planned_time is not null
  -- Each monthly file is sorted by *actual* time, so the June file also holds a few stops planned
  -- for 31 May that ran after midnight. Those are only the late ones, which would make May look
  -- terrible. Keep each stop only in the month it was planned for.
  and to_char(planned_time, 'YYYY-MM') = source_month
