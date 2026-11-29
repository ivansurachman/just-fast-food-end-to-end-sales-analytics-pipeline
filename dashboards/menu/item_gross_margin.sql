-- M13: item gross margin in rupiah. The percentage is its own card.
-- The UNKNOWN member stands for a menu item the source could not resolve; it has revenue but no cost
-- of goods, so it would always show a 100% margin. Excluded, because that margin is an artefact.
select
    menu_item_key,
    sum(line_amount) as line_amount,
    sum(line_cogs) as line_cogs,
    sum(line_amount) - sum(line_cogs) as gross_margin
from mart_item_day
where order_date >= date '2026-10-01'
  and menu_item_key <> 'UNKNOWN'
group by menu_item_key
order by gross_margin desc
