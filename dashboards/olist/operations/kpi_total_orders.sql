-- Olist Operations KPI: total orders across all operating hours.
select
    coalesce(sum(total_orders), 0) as total_orders
from mart_hourly
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
