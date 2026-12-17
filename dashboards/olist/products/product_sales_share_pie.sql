-- Olist Products: sales mix pie (top 5 products + Lainnya), sized by BRL line_amount.
with per_item as (
    select
        menu_item_key,
        round(sum(line_amount)::numeric / 100.0, 2) as line_amount
    from mart_item_day
    where true
      [[and extract(year from order_date) = {{year}}]]
      [[and extract(month from order_date) = {{month}}]]
    group by menu_item_key
),
ranked as (
    select
        menu_item_key,
        line_amount,
        row_number() over (order by line_amount desc, menu_item_key) as rank
    from per_item
),
grouped as (
    select menu_item_key as item_label, line_amount
    from ranked
    where rank <= 5
    union all
    select 'Lainnya' as item_label, sum(line_amount) as line_amount
    from ranked
    where rank > 5
)
select
    item_label,
    line_amount,
    line_amount::numeric / nullif(sum(line_amount) over (), 0) as share
from grouped
where line_amount is not null
order by line_amount desc
