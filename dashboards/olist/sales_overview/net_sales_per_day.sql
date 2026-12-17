-- Olist Sales overview: daily net sales in BRL (centavos / 100), with optional Year/Month filters.
select
    order_date,
    round(sum(net_amount)::numeric / 100.0, 2) as net_sales
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
