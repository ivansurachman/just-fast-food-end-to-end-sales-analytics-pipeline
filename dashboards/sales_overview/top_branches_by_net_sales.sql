-- Top 10 branches by net sales with human-readable branch names and cities.
select
    coalesce(b.branch_name, 'Branch ' || s.branch_key::text) as branch_name,
    coalesce(b.city, '') as city,
    sum(s.net_amount) as net_sales
from mart_sales_day_branch_channel as s
left join dim_branch as b on b.branch_key = s.branch_key
where s.order_date >= date '2026-10-01'
  [[and extract(year from s.order_date) = {{year}}]]
  [[and extract(month from s.order_date) = {{month}}]]
group by s.branch_key, b.branch_name, b.city
order by net_sales desc, s.branch_key
limit 10
