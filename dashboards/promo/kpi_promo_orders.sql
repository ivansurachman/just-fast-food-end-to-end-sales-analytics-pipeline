-- KPI: completed orders using any promotion (promo_key <> 'NONE').
select
    coalesce(sum(order_count) filter (where promo_key <> 'NONE'), 0) as promo_orders
from mart_promo_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
