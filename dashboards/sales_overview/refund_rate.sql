-- M5: refund rate, refunded orders over completed plus refunded orders.
--
-- The range is closed nine days before the newest order date: a refund arrives up to 8 days after the
-- order (docs/pipeline-design.md section 6, measured in docs/verification/T04-marts.md) plus one day
-- for the timestamp spill. The newest days would otherwise show only the part of their refunds that
-- has arrived, which reads as a drop that is not there.
select
    order_date,
    sum(refunded_orders)::numeric / nullif(sum(completed_orders) + sum(refunded_orders), 0) as refund_rate
from mart_sales_day_branch_channel
where order_date >= date '2026-10-01'
  and order_date <= (select max(order_date) from mart_sales_day_branch_channel) - 9
group by order_date
order by order_date
