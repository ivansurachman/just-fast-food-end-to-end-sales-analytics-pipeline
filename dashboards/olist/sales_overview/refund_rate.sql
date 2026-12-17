-- Olist Sales overview: refund rate (closed days only: excludes newest 9 days relative to max loaded date).
select
    order_date,
    sum(refunded_orders)::numeric / nullif(sum(completed_orders) + sum(refunded_orders), 0) as refund_rate
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
  and order_date <= (select max(order_date) from mart_sales_day_branch_channel) - 9
group by order_date
order by order_date
