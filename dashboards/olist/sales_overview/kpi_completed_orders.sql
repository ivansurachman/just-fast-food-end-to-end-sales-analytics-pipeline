-- Olist KPI: total completed orders.
select
    coalesce(sum(completed_orders), 0) as total_completed_orders
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
