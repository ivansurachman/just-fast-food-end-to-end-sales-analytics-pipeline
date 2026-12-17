-- Olist Operations: average orders by hour of day and weekday across filtered dates.
with weekday_dates as (
    select
        cast(extract(isodow from order_date) as integer) - 1 as weekday_number,
        count(distinct order_date) as dates_in_window
    from mart_hourly
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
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
where true
  [[and extract(year from h.order_date) = {{year}}]]
  [[and extract(month from h.order_date) = {{month}}]]
group by 1, 2, 3, w.dates_in_window
order by 1, 3
