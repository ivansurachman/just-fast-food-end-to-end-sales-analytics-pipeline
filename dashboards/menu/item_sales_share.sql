-- M12: item sales mix as a fraction of completed line sales.
select
    menu_item_key,
    sum(line_amount)::numeric / nullif(sum(sum(line_amount)) over (), 0) as share
from mart_item_day
where order_date >= date '2026-10-01'
group by menu_item_key
order by share desc
