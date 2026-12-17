-- Olist Sales overview: average order value in BRL (sum(net_amount)/100 / sum(completed_orders)).
select
    order_date,
    round(
        (sum(net_amount)::numeric / 100.0) / nullif(sum(completed_orders), 0),
        2
    ) as average_order_value
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
