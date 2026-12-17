-- Olist Sales overview: completed orders per day.
select
    order_date,
    sum(completed_orders) as completed_orders
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
