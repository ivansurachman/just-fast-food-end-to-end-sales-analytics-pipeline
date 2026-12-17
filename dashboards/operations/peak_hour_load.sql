-- M11: top 15 branches by 95th percentile hourly volume with branch name and city.
select
    coalesce(b.branch_name, 'Branch ' || hourly.branch_key::text) as branch_name,
    coalesce(b.city, '') as city,
    round(avg(hourly.hourly_orders), 1) as avg_hourly,
    percentile_cont(0.95) within group (order by hourly.hourly_orders) as p95_hourly
from (
    select
        branch_key,
        order_date,
        hour_local,
        sum(total_orders) as hourly_orders
    from mart_hourly
    where order_date >= date '2026-10-01'
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by 1, 2, 3
) as hourly
left join dim_branch as b on b.branch_key = hourly.branch_key
group by hourly.branch_key, b.branch_name, b.city
order by p95_hourly desc, avg_hourly desc, hourly.branch_key
limit 15
