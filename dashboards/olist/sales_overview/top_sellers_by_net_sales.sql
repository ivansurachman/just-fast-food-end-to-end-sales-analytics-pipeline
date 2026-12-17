-- Olist Sales overview: top 10 sellers by net sales in BRL with seller name and city.
select
    coalesce(b.branch_name, 'Seller ' || s.branch_key::text) as seller_name,
    coalesce(b.city, '') as city,
    sum(s.completed_orders) as completed_orders,
    round(sum(s.net_amount)::numeric / 100.0, 2) as net_sales
from mart_sales_day_branch_channel as s
left join dim_branch as b on b.branch_key = s.branch_key
where true
  [[and extract(year from s.order_date) = {{year}}]]
  [[and extract(month from s.order_date) = {{month}}]]
group by s.branch_key, b.branch_name, b.city
order by net_sales desc, s.branch_key
limit 10
