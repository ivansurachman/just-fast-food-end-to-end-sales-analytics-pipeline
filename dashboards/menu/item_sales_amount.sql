-- M12: item sales mix, completed line sales per menu item, in rupiah.
select
    menu_item_key,
    sum(line_amount) as line_amount
from mart_item_day
where order_date >= date '2026-10-01'
group by menu_item_key
order by line_amount desc
