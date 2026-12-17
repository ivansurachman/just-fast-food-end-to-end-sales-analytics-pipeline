-- Olist Seller & channel KPI: total marketplace completed orders.
select
    coalesce(sum(completed_orders), 0) as marketplace_completed_orders
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
