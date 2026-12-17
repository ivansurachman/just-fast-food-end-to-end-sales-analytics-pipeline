-- M13 + M12 consolidated detail table: item revenue, COGS, gross margin, and sales share (UNKNOWN excluded).
with per_item as (
    select
        i.menu_item_key,
        coalesce(m.item_name, i.menu_item_key) as item_name,
        coalesce(m.category, '') as category,
        sum(i.quantity) as quantity,
        sum(i.line_amount) as line_amount,
        sum(i.line_cogs) as line_cogs,
        sum(i.line_amount) - sum(i.line_cogs) as gross_margin
    from mart_item_day as i
    left join dim_menu_item as m on m.menu_item_key = i.menu_item_key
    where i.order_date >= date '2026-10-01'
      and i.menu_item_key <> 'UNKNOWN'
      [[and extract(year from i.order_date) = {{year}}]]
      [[and extract(month from i.order_date) = {{month}}]]
    group by i.menu_item_key, m.item_name, m.category
)
select
    item_name,
    category,
    quantity,
    line_amount,
    line_cogs,
    gross_margin,
    line_amount::numeric / nullif(sum(line_amount) over (), 0) as sales_share
from per_item
order by gross_margin desc, menu_item_key
