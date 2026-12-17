-- Olist Operations: peak-hour load per seller (p95 hourly orders, top 20 sellers).
select
    branch_key as seller_key,
    round(avg(hourly_orders), 1) as average_hourly_orders,
    percentile_cont(0.95) within group (order by hourly_orders) as peak_hour_orders_p95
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
group by branch_key
order by peak_hour_orders_p95 desc, sum(hourly_orders) desc, branch_key
limit 20
