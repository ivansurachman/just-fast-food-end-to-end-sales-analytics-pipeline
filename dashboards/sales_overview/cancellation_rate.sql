-- M4: cancellation rate, cancelled orders over all orders. The card shows the rate alone; a count
-- series next to a ratio of 0.03 would be invisible on the same axis.
select
    order_date,
    sum(cancelled_orders)::numeric / nullif(sum(total_orders), 0) as cancellation_rate
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
group by order_date
order by order_date
