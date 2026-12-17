-- Olist Operations KPI: overall late-arrival rate across received orders.
select
    sum(late_arrival_orders)::numeric / nullif(sum(orders_received), 0) as overall_late_rate
from mart_branch_coverage
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
