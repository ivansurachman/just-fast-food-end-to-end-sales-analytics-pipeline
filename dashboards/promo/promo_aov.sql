-- M16 context: AOV per promotion vs no-promotion baseline, with human-readable promo names.
with per_promo as (
    select
        promo_key,
        sum(order_count) as orders,
        sum(net_amount) as net_amount
    from mart_promo_day
    where order_date >= date '2026-10-01'
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by promo_key
)
select
    coalesce(dp.promo_name, p.promo_key) as promo_name,
    p.net_amount / nullif(p.orders, 0) as aov,
    n.aov as aov_without_promo
from per_promo as p
left join dim_promo as dp on dp.promo_key = p.promo_key
cross join (
    select net_amount / nullif(orders, 0) as aov from per_promo where promo_key = 'NONE'
) as n
where p.promo_key <> 'NONE'
order by aov desc, p.promo_key
