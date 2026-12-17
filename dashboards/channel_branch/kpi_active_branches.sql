-- KPI: distinct branches with completed orders in the filtered window.
select
    count(distinct branch_key) filter (where completed_orders > 0) as active_branches
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
