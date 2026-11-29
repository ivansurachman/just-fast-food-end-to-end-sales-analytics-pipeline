-- M15: discount rate by promo, discount over gross for completed orders, as a fraction.
select
    promo_key,
    sum(discount_amount)::numeric / nullif(sum(gross_amount), 0) as discount_rate
from mart_promo_day
where order_date >= date '2026-10-01'
group by promo_key
order by discount_rate desc
