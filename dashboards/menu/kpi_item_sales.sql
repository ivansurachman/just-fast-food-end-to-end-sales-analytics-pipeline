-- KPI: total completed item sales amount in rupiah.
select
    coalesce(sum(line_amount), 0) as total_item_sales
from mart_item_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
