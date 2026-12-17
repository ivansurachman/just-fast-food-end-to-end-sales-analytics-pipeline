-- M15: discount rate by promo (NONE excluded, joined with promo_name).
select
    coalesce(dp.promo_name, p.promo_key) as promo_name,
    sum(p.discount_amount)::numeric / nullif(sum(p.gross_amount), 0) as discount_rate
from mart_promo_day as p
left join dim_promo as dp on dp.promo_key = p.promo_key
where p.order_date >= date '2026-10-01'
  and p.promo_key <> 'NONE'
  [[and extract(year from p.order_date) = {{year}}]]
  [[and extract(month from p.order_date) = {{month}}]]
group by p.promo_key, dp.promo_name
order by discount_rate desc, p.promo_key
