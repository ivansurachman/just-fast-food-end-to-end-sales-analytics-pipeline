-- M12: item sales mix for the pie: the five largest items and everything else as one slice.
-- The pie is sized by line_amount; `share` is returned so the six shares can be checked to sum to 1.
with per_item as (
    select
        menu_item_key,
        sum(line_amount) as line_amount
    from mart_item_day
    where order_date >= date '2026-10-01'
    group by menu_item_key
),
ranked as (
    select
        menu_item_key,
        line_amount,
        row_number() over (order by line_amount desc) as rank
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
    line_amount::numeric / sum(line_amount) over () as share
from grouped
order by line_amount desc
