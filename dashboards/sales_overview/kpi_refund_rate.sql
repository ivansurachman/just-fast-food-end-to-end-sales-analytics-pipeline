-- KPI: overall refund rate across closed days (excludes newest 9 loaded days).
select
    sum(refunded_orders)::numeric
        / nullif(sum(completed_orders) + sum(refunded_orders), 0) as overall_refund_rate
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
  and order_date <= (select max(order_date) from mart_sales_day_branch_channel) - 9
