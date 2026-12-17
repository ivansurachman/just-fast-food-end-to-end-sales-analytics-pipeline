-- KPI: overall average order value for promotional orders.
select
    sum(net_amount) filter (where promo_key <> 'NONE')::numeric
        / nullif(sum(order_count) filter (where promo_key <> 'NONE'), 0)
        as promo_aov
from mart_promo_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
