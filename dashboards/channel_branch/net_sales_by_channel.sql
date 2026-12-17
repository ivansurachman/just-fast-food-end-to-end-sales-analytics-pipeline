-- Net sales by channel with optional Year/Month filters.
select
    channel_key,
    sum(net_amount) as net_sales
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by channel_key
order by net_sales desc
