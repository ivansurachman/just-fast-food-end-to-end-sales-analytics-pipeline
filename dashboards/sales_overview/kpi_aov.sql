-- KPI: overall average order value (sum(net_amount) / sum(completed_orders)).
select
    sum(net_amount)::numeric / nullif(sum(completed_orders), 0) as overall_aov
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
