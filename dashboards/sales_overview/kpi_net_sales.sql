-- KPI: total net sales across the filtered window (demo window >= 2026-10-01).
select
    coalesce(sum(net_amount), 0) as total_net_sales
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
