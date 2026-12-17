-- Card 1: net sales per day (M1), excluding 2026-09-30 spill-over partition.
select
    order_date,
    sum(net_amount) as net_sales
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
