-- Olist Products: top 10 products by quantity sold with English category labels.
select
    coalesce(m.item_name, i.menu_item_key) as product_name,
    sum(i.quantity) as quantity
from mart_item_day as i
left join dim_menu_item as m on m.menu_item_key = i.menu_item_key
where true
  [[and extract(year from i.order_date) = {{year}}]]
  [[and extract(month from i.order_date) = {{month}}]]
group by i.menu_item_key, m.item_name
order by quantity desc, i.menu_item_key
limit 10
