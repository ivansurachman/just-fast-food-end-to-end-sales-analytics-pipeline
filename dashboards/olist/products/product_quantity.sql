-- Olist Products: top 15 products by quantity sold.
select
    left(menu_item_key, 10) as product_key,
    sum(quantity) as quantity
from mart_item_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by menu_item_key
order by quantity desc, menu_item_key
limit 15
