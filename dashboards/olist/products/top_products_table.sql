-- Olist Products: top 25 products performance table with category, BRL sales, and share %.
with per_item as (
    select
        i.menu_item_key,
        coalesce(m.item_name, i.menu_item_key) as product_name,
        coalesce(m.category, 'uncategorized') as category,
        sum(i.quantity) as quantity,
        round(sum(i.line_amount)::numeric / 100.0, 2) as line_amount
    from mart_item_day as i
    left join dim_menu_item as m on m.menu_item_key = i.menu_item_key
    where true
      [[and extract(year from i.order_date) = {{year}}]]
      [[and extract(month from i.order_date) = {{month}}]]
    group by i.menu_item_key, m.item_name, m.category
)
select
    product_name,
    category,
    quantity,
    line_amount,
    line_amount / nullif(sum(line_amount) over (), 0) as sales_share
from per_item
order by line_amount desc, menu_item_key
limit 25
