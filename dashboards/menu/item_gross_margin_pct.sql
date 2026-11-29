-- M13: item gross margin as a fraction of line sales, on its own card.
-- The UNKNOWN member is excluded for the same reason as in item_gross_margin.sql: no cost, so the
-- 100% margin it would show is an artefact.
select
    menu_item_key,
    (sum(line_amount) - sum(line_cogs))::numeric / nullif(sum(line_amount), 0) as gross_margin_pct
from mart_item_day
where order_date >= date '2026-10-01'
  and menu_item_key <> 'UNKNOWN'
group by menu_item_key
order by gross_margin_pct desc
