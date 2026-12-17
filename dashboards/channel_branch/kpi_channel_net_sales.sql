-- KPI: total net sales across channels in the filtered window.
select
    coalesce(sum(net_amount), 0) as channel_net_sales
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
