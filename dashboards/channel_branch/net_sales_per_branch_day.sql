-- M8: net sales per expected branch-day, the ten strongest and the ten weakest branches. Whole
-- rupiah: the table ranks branches, the decimal part of the average adds nothing. Two blocks in one
-- card keep the comparison on the same scale; the last card of the page stays a table, not 120 bars.
with per_branch as (
    select
        branch_key,
        round(
            sum(net_amount) filter (where is_expected)::numeric
            / nullif(count(*) filter (where is_expected), 0)
        )::bigint as net_sales_per_branch_day
    from mart_branch_coverage
    where order_date >= date '2026-10-01'
    group by branch_key
),
ranked as (
    select
        branch_key,
        net_sales_per_branch_day,
        row_number() over (order by net_sales_per_branch_day desc) as top_rank,
        row_number() over (order by net_sales_per_branch_day asc) as bottom_rank
    from per_branch
)
select bucket, branch_key, net_sales_per_branch_day
from (
    select
        'top 10' as bucket,
        branch_key,
        net_sales_per_branch_day,
        top_rank as position
    from ranked
    where top_rank <= 10
    union all
    select 'bottom 10' as bucket, branch_key, net_sales_per_branch_day, bottom_rank
    from ranked
    where bottom_rank <= 10
) as top_bottom
order by bucket desc, position
