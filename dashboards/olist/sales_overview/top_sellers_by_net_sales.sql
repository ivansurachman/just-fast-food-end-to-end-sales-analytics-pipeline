-- Olist Sales overview: top 10 sellers by net sales in BRL.
select
    branch_key as seller_key,
    sum(completed_orders) as completed_orders,
    round(sum(net_amount)::numeric / 100.0, 2) as net_sales
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by branch_key
order by net_sales desc, branch_key
limit 10
