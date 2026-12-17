-- Olist Operations: peak-hour load per seller (top 15) with readable seller name and city.
select
    coalesce(b.branch_name, 'Seller ' || hourly.branch_key::text) as seller_name,
    round(avg(hourly.hourly_orders), 1) as avg_hourly,
    percentile_cont(0.95) within group (order by hourly.hourly_orders) as p95_hourly
from (
    select
        branch_key,
        order_date,
        hour_local,
        sum(total_orders) as hourly_orders
    from mart_hourly
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by 1, 2, 3
) as hourly
left join dim_branch as b on b.branch_key = hourly.branch_key
group by hourly.branch_key, b.branch_name
order by p95_hourly desc, sum(hourly.hourly_orders) desc, hourly.branch_key
limit 15
