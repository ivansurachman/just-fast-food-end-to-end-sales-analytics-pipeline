-- Olist Products KPI: total product sales in BRL.
select
    round(coalesce(sum(line_amount), 0)::numeric / 100.0, 2) as total_product_sales
from mart_item_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
