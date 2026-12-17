-- Olist Seller & channel KPI: total marketplace net sales in BRL.
select
    round(coalesce(sum(net_amount), 0)::numeric / 100.0, 2) as marketplace_net_sales
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
