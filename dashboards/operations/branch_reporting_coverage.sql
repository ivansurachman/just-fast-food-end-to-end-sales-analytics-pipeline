-- M17: branch reporting coverage as a fraction of expected branch-days. The counts are context for the
-- denominator and stay out of the card; 120 expected days against 119 received would share no axis.
select
    order_date,
    count(*) filter (where is_expected and orders_received > 0)::numeric
        / nullif(count(*) filter (where is_expected), 0) as coverage
from mart_branch_coverage
where order_date >= date '2026-10-01'
group by order_date
order by order_date
