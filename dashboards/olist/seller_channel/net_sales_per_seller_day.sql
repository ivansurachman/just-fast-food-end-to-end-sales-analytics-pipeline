-- Olist Seller & channel: top 10 strongest and bottom 10 active sellers by net sales per expected day (BRL).
with per_seller as (
    select
        branch_key,
        round(
            (sum(net_amount) filter (where is_expected)::numeric / 100.0)
            / nullif(count(*) filter (where is_expected), 0),
            2
        ) as net_sales_per_seller_day
    from mart_branch_coverage
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by branch_key
    having sum(orders_received) > 0 and sum(net_amount) > 0
),
ranked as (
    select
        branch_key,
        net_sales_per_seller_day,
        row_number() over (order by net_sales_per_seller_day desc, branch_key) as top_rank,
        row_number() over (order by net_sales_per_seller_day asc, branch_key) as bottom_rank
    from per_seller
)
select bucket, branch_key as seller_key, net_sales_per_seller_day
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
order by bucket desc, position
