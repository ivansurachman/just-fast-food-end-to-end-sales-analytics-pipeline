-- M16 context: average order value per promo, in rupiah, next to orders without a promotion.
with per_promo as (
    select
        promo_key,
        sum(order_count) as orders,
        sum(net_amount) as net_amount
    from mart_promo_day
    where order_date >= date '2026-10-01'
    group by promo_key
)
select
    p.promo_key,
    p.net_amount / nullif(p.orders, 0) as aov,
    n.aov as aov_without_promo
from per_promo as p
cross join (
    select net_amount / nullif(orders, 0) as aov from per_promo where promo_key = 'NONE'
) as n
where p.promo_key <> 'NONE'
order by aov desc
