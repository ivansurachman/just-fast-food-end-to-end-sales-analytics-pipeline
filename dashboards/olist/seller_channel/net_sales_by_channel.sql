-- Olist Seller & channel: net sales by channel in BRL (single olist_marketplace channel).
select
    channel_key,
    round(sum(net_amount)::numeric / 100.0, 2) as net_sales
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by channel_key
order by net_sales desc
