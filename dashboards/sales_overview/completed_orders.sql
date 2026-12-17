-- M2: completed orders per day (line chart for dense 48-day time series).
select
    order_date,
    sum(completed_orders) as completed_orders
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
