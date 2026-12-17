-- Olist Seller & channel: payment method share pie (card, boleto, voucher, etc.).
select
    payment_method,
    round(sum(net_amount)::numeric / 100.0, 2) as net_sales
from mart_payment_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by payment_method
having sum(net_amount) > 0
order by net_sales desc
