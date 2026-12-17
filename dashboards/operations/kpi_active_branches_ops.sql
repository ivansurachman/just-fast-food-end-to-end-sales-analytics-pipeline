-- KPI: distinct branches reporting at least one order in the filtered window.
select
    count(distinct branch_key) filter (where orders_received > 0) as active_branches
from mart_branch_coverage
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
