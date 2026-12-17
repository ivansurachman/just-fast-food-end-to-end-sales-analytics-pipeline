-- Net sales mix by payment method from mart_payment_day.
select
    payment_method,
    sum(net_amount) as net_sales
from mart_payment_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by payment_method
order by net_sales desc
