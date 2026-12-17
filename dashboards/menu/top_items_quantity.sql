-- Top 10 menu items by quantity sold with human-readable item names.
select
    coalesce(m.item_name, i.menu_item_key) as item_name,
    sum(i.quantity) as quantity
from mart_item_day as i
left join dim_menu_item as m on m.menu_item_key = i.menu_item_key
where i.order_date >= date '2026-10-01'
  [[and extract(year from i.order_date) = {{year}}]]
  [[and extract(month from i.order_date) = {{month}}]]
group by i.menu_item_key, m.item_name
order by quantity desc, i.menu_item_key
limit 10
