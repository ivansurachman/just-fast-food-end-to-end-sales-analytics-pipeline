-- M7: contribution margin as a fraction of net sales, on its own card.
select
    channel_key,
    (sum(net_amount) - sum(cogs_amount) - sum(commission_amount))::numeric
        / nullif(sum(net_amount), 0) as contribution_margin_pct
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
group by channel_key
order by contribution_margin_pct desc
