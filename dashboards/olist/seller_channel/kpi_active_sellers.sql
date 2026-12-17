-- Olist Seller & channel KPI: distinct active sellers with orders in filtered window.
select
    count(distinct branch_key) filter (where completed_orders > 0) as active_sellers
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
