-- KPI: weighted discount rate across promotional orders.
select
    sum(discount_amount) filter (where promo_key <> 'NONE')::numeric
        / nullif(sum(gross_amount) filter (where promo_key <> 'NONE'), 0)
        as overall_discount_rate
from mart_promo_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
