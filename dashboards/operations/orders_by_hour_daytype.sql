-- M10 redesigned: Weekday vs Weekend hourly order curve (eliminates 7-line spaghetti).
with bucket_dates as (
    select
        case when extract(isodow from order_date) >= 6 then 'Weekend' else 'Weekday' end as day_type,
        count(distinct order_date) as dates_in_window
    from mart_hourly
    where order_date >= date '2026-10-01'
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by 1
)
select
    case when extract(isodow from h.order_date) >= 6 then 'Weekend' else 'Weekday' end as day_type,
    h.hour_local,
    round(
        sum(h.total_orders)::numeric / nullif(d.dates_in_window, 0), 1
    ) as average_orders
from mart_hourly as h
inner join bucket_dates as d
    on d.day_type = case when extract(isodow from h.order_date) >= 6 then 'Weekend' else 'Weekday' end
where h.order_date >= date '2026-10-01'
  [[and extract(year from h.order_date) = {{year}}]]
  [[and extract(month from h.order_date) = {{month}}]]
group by 1, 2, d.dates_in_window
order by 1, 2
