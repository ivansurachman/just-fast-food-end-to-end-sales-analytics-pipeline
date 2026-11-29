-- M12: item sales mix, quantity sold per menu item. A count and a rupiah amount are 10^7 apart, so
-- each has its own card.
select
    menu_item_key,
    sum(quantity) as quantity
from mart_item_day
where order_date >= date '2026-10-01'
group by menu_item_key
order by quantity desc
