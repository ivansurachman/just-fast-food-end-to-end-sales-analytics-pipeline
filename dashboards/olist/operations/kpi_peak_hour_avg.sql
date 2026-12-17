-- Olist Operations KPI: average orders during the busiest hour of the day.
with per_hour as (
    select
        hour_local,
        sum(total_orders)::numeric / nullif(count(distinct order_date), 0) as avg_orders
    from mart_hourly
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by hour_local
)
select
    round(max(avg_orders), 0) as peak_hour_avg_orders
from per_hour
