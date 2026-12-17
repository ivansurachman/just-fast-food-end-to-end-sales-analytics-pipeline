-- M4: cancellation rate, cancelled orders over all orders.
select
    order_date,
    sum(cancelled_orders)::numeric / nullif(sum(total_orders), 0) as cancellation_rate
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
