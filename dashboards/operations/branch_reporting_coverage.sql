-- M17: branch reporting coverage (0.90..1.00 scale with 100% SLA goal line).
select
    order_date,
    count(*) filter (where is_expected and orders_received > 0)::numeric
        / nullif(count(*) filter (where is_expected), 0) as coverage
from mart_branch_coverage
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by order_date
order by order_date
