-- Olist Products KPI: distinct products sold in the filtered window.
select
    count(distinct menu_item_key) filter (where quantity > 0) as active_products
from mart_item_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
