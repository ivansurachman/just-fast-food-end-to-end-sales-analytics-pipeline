-- M6: net sales by channel. The share is a separate card, because a 0.34 ratio on the same axis as
-- rupiah in the billions cannot be read.
select
    channel_key,
    sum(net_amount) as net_sales
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
group by channel_key
order by net_sales desc
