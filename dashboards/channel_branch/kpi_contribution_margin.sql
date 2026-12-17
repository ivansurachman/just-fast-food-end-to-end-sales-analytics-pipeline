-- KPI: total contribution margin (net_sales - cogs - commission).
select
    coalesce(sum(net_amount) - sum(cogs_amount) - sum(commission_amount), 0)
        as total_contribution_margin
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
