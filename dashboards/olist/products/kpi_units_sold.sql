-- Olist Products KPI: total item units sold.
select
    coalesce(sum(quantity), 0) as total_units_sold
from mart_item_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
