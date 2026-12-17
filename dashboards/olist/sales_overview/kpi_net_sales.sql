-- Olist KPI: total net sales in BRL (centavos / 100).
select
    round(coalesce(sum(net_amount), 0)::numeric / 100.0, 2) as total_net_sales
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
