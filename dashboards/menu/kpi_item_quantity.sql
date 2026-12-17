-- KPI: total item units sold across the filtered window.
select
    coalesce(sum(quantity), 0) as total_quantity
from mart_item_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
