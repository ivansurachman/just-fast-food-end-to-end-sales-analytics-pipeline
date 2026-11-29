-- M10: average order volume by hour of day and weekday, so every weekday is on the same scale
-- whatever number of dates the window holds for it (7 here, 6 for Wednesday).
--
-- weekday_number counts from Monday = 0, the same convention as dim_date, so the card does not need
-- the DuckDB dimension in PostgreSQL. The average is total orders over the dates of that weekday:
-- sum(total_orders) / count(distinct order_date) for the weekday, never a per-row average.
with weekday_dates as (
    select
        cast(extract(isodow from order_date) as integer) - 1 as weekday_number,
        count(distinct order_date) as dates_in_window
    from mart_hourly
    where order_date >= date '2026-10-01'
    group by 1
)
select
    cast(extract(isodow from h.order_date) as integer) - 1 as weekday_number,
    to_char(h.order_date, 'Dy') as weekday,
    h.hour_local,
    round(
        sum(h.total_orders)::numeric / nullif(w.dates_in_window, 0), 1
    ) as average_orders
from mart_hourly as h
inner join weekday_dates as w
    on w.weekday_number = cast(extract(isodow from h.order_date) as integer) - 1
where h.order_date >= date '2026-10-01'
group by 1, 2, 3, w.dates_in_window
order by 1, 3
