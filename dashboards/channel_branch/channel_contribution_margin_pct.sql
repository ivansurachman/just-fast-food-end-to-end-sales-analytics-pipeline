-- M7: channel contribution margin % (ratio of sums).
select
    channel_key,
    (sum(net_amount) - sum(cogs_amount) - sum(commission_amount))::numeric
        / nullif(sum(net_amount), 0) as contribution_margin_pct
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by channel_key
order by contribution_margin_pct desc
