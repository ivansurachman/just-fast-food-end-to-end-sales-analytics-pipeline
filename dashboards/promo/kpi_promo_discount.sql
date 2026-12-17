-- KPI: total promo discount amount across active promos.
select
    coalesce(sum(discount_amount) filter (where promo_key <> 'NONE'), 0) as total_discount_amount
from mart_promo_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
