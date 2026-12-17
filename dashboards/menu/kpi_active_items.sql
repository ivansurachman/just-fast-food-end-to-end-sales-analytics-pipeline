-- KPI: count of active resolved menu items sold in the filtered window.
select
    count(distinct menu_item_key) filter (where quantity > 0 and menu_item_key <> 'UNKNOWN')
        as active_menu_items
from mart_item_day
where order_date >= date '2026-10-01'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
