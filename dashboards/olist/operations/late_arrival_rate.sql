-- Olist Operations: daily share of received orders flagged as late arrivals (approved on D+1).
select
    order_date,
    sum(late_arrival_orders)::numeric / nullif(sum(orders_received), 0) as late_arrival_rate
from mart_branch_coverage
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
