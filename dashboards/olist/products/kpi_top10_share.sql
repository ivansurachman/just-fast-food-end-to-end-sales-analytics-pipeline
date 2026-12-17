-- Olist Products KPI: share of sales held by top 10 products (highlights long tail).
with per_product as (
    select
        menu_item_key,
        sum(line_amount) as line_amount
    from mart_item_day
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by menu_item_key
),
ranked as (
    select
        line_amount,
        row_number() over (order by line_amount desc, menu_item_key) as rnk,
        sum(line_amount) over () as total_sales
    from per_product
)
select
    sum(line_amount) filter (where rnk <= 10)::numeric / nullif(max(total_sales), 0)
        as top10_share
from ranked
