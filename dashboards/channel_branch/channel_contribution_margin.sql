-- M7: channel contribution margin in rupiah. The percentage is its own card.
select
    channel_key,
    sum(net_amount) as net_sales,
    sum(cogs_amount) as cogs_amount,
    sum(commission_amount) as commission_amount,
    sum(net_amount) - sum(cogs_amount) - sum(commission_amount) as contribution_margin
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
group by channel_key
order by contribution_margin desc
