-- M8: net sales per expected branch-day. Only the ratio is drawn; the numerator (net sales) and the
-- denominator (expected days) live in mart_branch_coverage and are mixed magnitudes on one axis.
select
    branch_key,
    sum(net_amount) filter (where is_expected)
        / nullif(count(*) filter (where is_expected), 0) as net_sales_per_branch_day
from mart_branch_coverage
where order_date >= date '2026-10-01'
group by branch_key
order by net_sales_per_branch_day desc
