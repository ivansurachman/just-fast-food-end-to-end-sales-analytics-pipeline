-- M5: refund rate (closed days only: excludes newest 9 loaded days because refunds arrive up to D+8).
select
    order_date,
    sum(refunded_orders)::numeric / nullif(sum(completed_orders) + sum(refunded_orders), 0) as refund_rate
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
  and order_date <= (select max(order_date) from mart_sales_day_branch_channel) - 9
group by order_date
order by order_date
