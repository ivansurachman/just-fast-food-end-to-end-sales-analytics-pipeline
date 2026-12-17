-- KPI: weighted gross margin % across resolved menu items (UNKNOWN excluded).
select
    (sum(line_amount) - sum(line_cogs))::numeric / nullif(sum(line_amount), 0)
        as weighted_gross_margin_pct
from mart_item_day
where order_date >= date '2026-10-01'
  and menu_item_key <> 'UNKNOWN'
  [[and extract(year from order_date) = {{year}}]]
  [[and extract(month from order_date) = {{month}}]]
