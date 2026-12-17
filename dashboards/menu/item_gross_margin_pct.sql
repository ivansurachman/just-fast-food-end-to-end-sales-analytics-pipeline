-- M13: item gross margin % ranked horizontally (UNKNOWN excluded).
select
    coalesce(m.item_name, i.menu_item_key) as item_name,
    (sum(i.line_amount) - sum(i.line_cogs))::numeric / nullif(sum(i.line_amount), 0)
        as gross_margin_pct
from mart_item_day as i
left join dim_menu_item as m on m.menu_item_key = i.menu_item_key
where i.order_date >= date '2026-10-01'
  and i.menu_item_key <> 'UNKNOWN'
  [[and extract(year from i.order_date) = {{year}}]]
  [[and extract(month from i.order_date) = {{month}}]]
group by i.menu_item_key, m.item_name
order by gross_margin_pct desc, i.menu_item_key
limit 10
