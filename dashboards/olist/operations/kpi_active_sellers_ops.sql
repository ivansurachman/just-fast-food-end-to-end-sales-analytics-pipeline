-- Olist Operations KPI: active sellers receiving at least one order.
select
    count(distinct branch_key) filter (where orders_received > 0) as active_sellers
from mart_branch_coverage
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
