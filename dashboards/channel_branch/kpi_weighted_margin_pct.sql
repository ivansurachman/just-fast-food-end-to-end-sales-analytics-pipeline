-- KPI: weighted contribution margin percentage across channels.
select
    (sum(net_amount) - sum(cogs_amount) - sum(commission_amount))::numeric
        / nullif(sum(net_amount), 0) as weighted_margin_pct
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
