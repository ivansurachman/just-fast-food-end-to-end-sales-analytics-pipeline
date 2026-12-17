-- M16 diverging lift: separates positive_lift and negative_lift series for conditional colors.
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
),
with_aov as (
    select promo_key, net_amount::numeric / nullif(orders, 0) as aov from per_promo
),
with_lift as (
    select
        p.promo_key,
        (p.aov - b.aov) / nullif(b.aov, 0) as lift
    from with_aov as p
    cross join (select aov from with_aov where promo_key = 'NONE') as b
    where p.promo_key <> 'NONE'
)
select
    coalesce(dp.promo_name, w.promo_key) as promo_name,
    case when w.lift >= 0 then w.lift end as positive_lift,
    case when w.lift < 0 then w.lift end as negative_lift
from with_lift as w
left join dim_promo as dp on dp.promo_key = w.promo_key
order by w.lift desc, w.promo_key
