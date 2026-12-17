-- Olist Products: top 15 products by sales amount in BRL.
select
    left(menu_item_key, 10) as product_key,
    round(sum(line_amount)::numeric / 100.0, 2) as line_amount
from mart_item_day
where true
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
group by menu_item_key
order by line_amount desc, menu_item_key
limit 15
