-- Olist Sales overview & Seller channel: net sales in BRL by payment method.
select
    payment_method,
    round(sum(net_amount)::numeric / 100.0, 2) as net_sales
from mart_payment_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by payment_method
order by net_sales desc
