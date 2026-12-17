-- KPI: total completed orders across the filtered window.
select
    coalesce(sum(completed_orders), 0) as total_completed_orders
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
