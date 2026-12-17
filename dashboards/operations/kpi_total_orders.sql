-- KPI: total orders across all operating hours in the filtered window.
select
    coalesce(sum(total_orders), 0) as total_orders
from mart_hourly
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
