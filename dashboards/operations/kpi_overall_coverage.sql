-- KPI: overall branch reporting coverage fraction across expected branch-days.
select
    count(*) filter (where is_expected and orders_received > 0)::numeric
        / nullif(count(*) filter (where is_expected), 0) as overall_coverage
from mart_branch_coverage
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
