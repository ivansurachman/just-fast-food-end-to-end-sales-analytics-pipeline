-- Olist Products: top 15 products share of total filtered sales amount.
with per_item as (
    select
        menu_item_key,
        left(menu_item_key, 10) as product_key,
        sum(line_amount) as line_amount
    from mart_item_day
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by menu_item_key
),
with_share as (
    select
        menu_item_key,
        product_key,
        line_amount::numeric / nullif(sum(line_amount) over (), 0) as share
    from per_item
)
select
    product_key,
    share
from with_share
order by share desc, menu_item_key
limit 15
