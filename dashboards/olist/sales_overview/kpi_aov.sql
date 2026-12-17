-- Olist KPI: overall average order value in BRL.
select
    round(
        (sum(net_amount)::numeric / 100.0) / nullif(sum(completed_orders), 0),
        2
    ) as overall_aov
from mart_sales_day_branch_channel
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
