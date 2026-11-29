-- M6: net sales mix by channel, as a fraction of completed net sales.
select
    channel_key,
    sum(net_amount)::numeric / nullif(sum(sum(net_amount)) over (), 0) as share
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
group by channel_key
order by share desc
