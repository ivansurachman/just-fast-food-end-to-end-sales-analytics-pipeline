-- Orders by channel inside the same demo/filtered date window (aligned across the entire page).
select
    channel_key,
    sum(total_orders) as orders
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by channel_key
order by orders desc
