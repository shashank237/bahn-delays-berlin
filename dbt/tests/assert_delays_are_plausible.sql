-- A singular test: fails if more than 0.1% of stops have a delay that can't be right
-- (more than 10 minutes early, or more than 12 hours late). A few odd rows are
-- normal in real API data, a lot of them would mean a bug in our delay calculation.

with checks as (
    select
        count(*) as total,
        count(*) filter (where delay_min < -10 or delay_min > 720) as implausible
    from {{ ref('stg_stops') }}
)

select *
from checks
where implausible > 0.001 * total
