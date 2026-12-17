-- Olist Seller & channel: top 10 & bottom 10 active sellers by net sales per day with seller name & city.
with per_seller as (
    select
        c.branch_key,
        round(
            (sum(c.net_amount) filter (where c.is_expected)::numeric / 100.0)
            / nullif(count(*) filter (where c.is_expected), 0),
            2
        ) as net_sales_per_seller_day
    from mart_branch_coverage as c
    where true
      [[and extract(year from c.order_date) = {{year}}]]
      [[and extract(month from c.order_date) = {{month}}]]
    group by c.branch_key
    having sum(c.orders_received) > 0 and sum(c.net_amount) > 0
),
ranked as (
    select
        branch_key,
        net_sales_per_seller_day,
        row_number() over (order by net_sales_per_seller_day desc, branch_key) as top_rank,
        row_number() over (order by net_sales_per_seller_day asc, branch_key) as bottom_rank
    from per_seller
)
select
    top_bottom.bucket,
    coalesce(b.branch_name, 'Seller ' || top_bottom.branch_key::text) as seller_name,
    coalesce(b.city, '') as city,
    coalesce(b.region, '') as state,
    top_bottom.net_sales_per_seller_day
from (
    select
        'top 10' as bucket,
        branch_key,
        net_sales_per_seller_day,
        top_rank as position
    from ranked
    where top_rank <= 10
    union all
    select 'bottom 10' as bucket, branch_key, net_sales_per_seller_day, bottom_rank
    from ranked
    where bottom_rank <= 10
) as top_bottom
left join dim_branch as b on b.branch_key = top_bottom.branch_key
order by top_bottom.bucket desc, top_bottom.position
