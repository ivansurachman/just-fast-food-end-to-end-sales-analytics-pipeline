-- Olist Seller & channel KPI: distinct active payment methods.
select
    count(distinct payment_method) filter (where completed_orders > 0) as payment_methods
from mart_payment_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
