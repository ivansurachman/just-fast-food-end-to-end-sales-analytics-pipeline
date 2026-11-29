-- M13: item gross margin in rupiah. The percentage is its own card.
select
    menu_item_key,
    sum(line_amount) as line_amount,
    sum(line_cogs) as line_cogs,
    sum(line_amount) - sum(line_cogs) as gross_margin
from mart_item_day
where order_date >= date '2026-10-01'
group by menu_item_key
order by gross_margin desc
