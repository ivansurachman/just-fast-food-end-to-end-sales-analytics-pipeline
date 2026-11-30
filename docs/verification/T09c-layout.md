opencode-go/deepseek-v4.1-flash

# T09c verification: pie percentages, promo labels, branch-day table, low-sales diagnosis

Task: Ivan's T09c follow-up. Branch `task/T09c-layout` from `main` at `147c680`. Date 2026-11-30.
No mart, dbt model, DAG or pipeline SQL changed; the work is in `dashboards/`. The in-app browser was
used to read back the rendered labels and table rows that items 1, 2 and 3 require; Ivan asked for the
screenshots at the end and they were retaken (section 5).

## 1. Pie percentages on the slices

**The setting that works.** With the fraction `share` as `pie.metric`, Metabase v0.65.3 leaves the
inside percentage labels blank even with `pie.percent_visibility: inside`: the cards showed `" "` in
the SVG text. A temporary card over the same channels with `sum(net_amount)` as the metric rendered
`34.1%`, `18.8%`, `18.4%`, `18.3%`, `10.4%` inside the slices. The metric must therefore be a raw
amount; the pie computes each slice's percentage. The temporary card was archived, and the orphan
check in `setup.py` reported it until it was (section 5).

Stored settings (read back from the API):

```
Net sales share by channel (pie):
  {"pie.dimension": "channel_key", "pie.metric": "net_sales",
   "pie.percent_visibility": "inside", "pie.decimal_places": 2,
   "pie.show_legend": true, "pie.show_total": false}
Item sales share (pie):
  {"pie.dimension": "item_label", "pie.metric": "line_amount",
   "pie.percent_visibility": "inside", "pie.decimal_places": 2,
   "pie.show_legend": true, "pie.show_total": false}
```

The channel pie keeps its five channels and uses `net_sales_by_channel.sql`; its percentages read
from the rendered page are `34.10% 18.82% 18.40% 18.26% 10.42%` (100.00).

**The item pie is grouped in SQL**: the five largest items and one `Lainnya` slice, in
`dashboards/menu/item_sales_share_pie.sql`. The pie is sized by `line_amount`; `share` is returned
so the six shares can be checked.

```sql
with per_item as (
    select menu_item_key, sum(line_amount) as line_amount
    from mart_item_day
    where order_date >= date '2026-10-01'
    group by menu_item_key
),
ranked as (
    select menu_item_key, line_amount,
           row_number() over (order by line_amount desc) as rank
    from per_item
),
grouped as (
    select menu_item_key as item_label, line_amount from ranked where rank <= 5
    union all
    select 'Lainnya' as item_label, sum(line_amount) as line_amount
    from ranked where rank > 5
)
select item_label, line_amount,
       line_amount::numeric / sum(line_amount) over () as share
from grouped
order by line_amount desc
```

Run in `psql` (`analytics`):

```
 item_label | line_amount |         share
------------+-------------+------------------------
 Lainnya    | 14907880000 | 0.39125371369897146266
 MI-001     |  5527256000 | 0.14506150013046269562
 MI-008     |  4838236000 | 0.12697833647386864488
 MI-003     |  4756596000 | 0.12483571437157213926
 MI-002     |  4627128000 | 0.12143785794898365335
 MI-004     |  3445750000 | 0.09043287737614140424
(6 rows)

 rows |       share_sum        | share_rounded
------+----------------------+---------------
    6 | 1.00000000000000000001 |      1.000000
```

The rendered item pie shows six labels: `39.13% 14.51% 12.70% 12.48% 12.14% 9.04%` (100.00).

Both pies are 24 units wide and 10 high. At half width and 6 high the chart is about 214 px and the
label fitter hides most labels; at 398 px every label fits. The pages therefore grew: Channel pie at
row 6, margin % row 16, margin table row 22, branch-day row 29; Menu pie row 12, margin table row 22.

## 2. Promo x-axis labels

`Discount rate by promo` keeps its position (0,0,12x6) and adds:

```
"graph.x_axis.axis_enabled": "rotate-45"
```

All seven labels are in the rendered SVG: `PRM-06, PRM-03, PRM-05, PRM-04, PRM-02, PRM-01, NONE`.

## 3. Net sales per branch-day shows all 20 rows

The card is 24 wide and 19 units tall at row 29, not split. Rendered page check: the table has 21
`role="row"` elements (one header + 20 data rows), the last row is `bottom 10, 69, 3,892,425`, and
the table's scroll container reports `clientHeight 796 = scrollHeight 796`, so no row needs a scroll.
The card count stays 25.

## 4. Why branches 119 and 83 are about a quarter of the top

`dim_branch` (DuckDB) for the five branches:

```sql
select branch_key, branch_code, branch_name, city, region, outlet_type, size_tier, open_date
from dim_branch
where branch_key in (119, 83, 42, 56, 66)
order by branch_key
```

| branch | city / region | outlet_type | size_tier | open_date |
|---|---|---|---|---|
| 42 | Depok / Jabodetabek | restaurant | large | 2022-05-21 |
| 56 | Jakarta / Jabodetabek | restaurant | large | 2025-11-16 |
| 66 | Jakarta / Jabodetabek | restaurant | large | 2024-10-15 |
| 83 | Depok / Jabodetabek | cloud_kitchen | small | 2020-03-06 |
| 119 | Palembang / Sumatera | cloud_kitchen | small | 2024-09-27 |

`mart_branch_coverage` over the window:

```sql
select branch_key,
       count(*) filter (where is_expected) as expected_days,
       count(*) filter (where is_expected and orders_received > 0) as received_days,
       sum(orders_received) as orders_received,
       sum(late_arrival_orders) as late_orders,
       sum(net_amount) as net_amount,
       round(sum(net_amount) filter (where is_expected)::numeric
             / nullif(count(*) filter (where is_expected), 0)) as net_per_expected_day,
       min(order_date) filter (where is_expected) as first_expected,
       max(order_date) filter (where is_expected) as last_expected
from mart_branch_coverage
where branch_key in (119, 83, 42, 56, 66)
group by 1
order by 1
```

| branch | expected days | received days | net sales | net sales per expected day |
|---|---|---|---|---|
| 42 | 48 | 48 | 543,456,000 | 11,322,000 |
| 56 | 48 | 48 | 536,441,750 | 11,175,870 |
| 66 | 48 | 48 | 532,710,150 | 10,998,128 |
| 83 | 48 | 48 | 155,277,850 | 3,234,955 |
| 119 | 48 | 47 | 121,988,250 | 2,541,422 |

Channels with orders (`mart_sales_day_branch_channel`):

```sql
select branch_key, channel_key, sum(total_orders) as orders, sum(net_amount) as net_sales
from mart_sales_day_branch_channel
where branch_key in (119, 83, 42, 56, 66)
group by 1, 2
order by 1, 3 desc
```

42, 56 and 66 have all five (`offline_dine_in`, `offline_takeaway`, `grabfood`, `gofood`,
`shopeefood`); 83 and 119 have only `grabfood`, `gofood`, `shopeefood`.

The generator makes both differences on purpose:

- `default_config.yaml:87-90`: `size_tiers {small: 0.65, large: 1.45}`, `cloud_kitchen_mult: 0.7`.
- `plan.py:50-51`: a cloud kitchen's expected orders are multiplied by 0.7.
- `plan.py:69-71`: a cloud kitchen gets `online_share = 1.0`, so it has no dine-in or takeaway.
- `default_config.yaml:35,37`: region volume 1.15 (Jabodetabek) vs 0.92 (Sumatera).

The arithmetic matches the table: 83 vs 42 is `0.65 * 0.7 / 1.45 = 0.314` predicted and
`3,234,955 / 11,322,000 = 0.286` observed (same region); 119 vs 42 is
`0.65 * 0.7 * 0.92 / (1.45 * 1.15) = 0.251` predicted and `2,541,422 / 11,322,000 = 0.224` observed.
The remaining gap is the channel mix (online-only baskets) and, for 119, the one missing branch-day
(47 of 48). The open dates are before the window, so a late opening does not explain it.

**Verdict: explained, not a data anomaly.** The low branches are small cloud kitchens, one of them
in a lower-volume region. The missing day for 119 is the known branch-dropout defect and costs about
2% of its per-day value; it does not cause the four-fold gap. No STOP.

## 5. Rebuild, idempotence, counts

`python dashboards/setup.py`, two final runs:

```
25 cards checked, 25 returned rows, 0 failed, 0 orphan
25 cards checked, 25 returned rows, 0 failed, 0 orphan
```

The card count is still **25** (two pies, no split table), so no document count changed; `git grep`
still finds 25 in the README, conclusion and architecture. The temporary card used in section 1
showed up as `orphan card: TMP pie raw amounts` while it existed; it is archived and the final runs
show zero orphans.

### Screenshots (Ivan asked at the end)

The five PNGs were retaken on 2026-11-30 with the in-app browser: one full-page shot per page, no
stitching, the inner scroll container expanded to its content height and tooltips hidden.

```
docs/slides/img/dashboard-sales-overview.png   1062x1519
docs/slides/img/dashboard-channel-branch.png   1062x2393
docs/slides/img/dashboard-operations.png       1062x967
docs/slides/img/dashboard-menu.png             1062x1703
docs/slides/img/dashboard-promo.png            1077x886
```

The channel and menu pages are much taller than in T09b because the pies are 10 units and the
branch-day table is 19; the shots show the pie percentages, the seven rotated promo labels, the
20-row branch table and the six-row promo AOV table. The README keeps the new date and the note.

## Checks

```
python -m ruff check .           All checks passed!
python -m ruff format --check .  67 files already formatted
python -m mypy                    Success: no issues found in 24 source files
python -m pytest -q              52 passed, 3 skipped in 2.52s
```

The three skips are the SeaweedFS cases (no S3 credentials exported). The generator was not touched.

## Diff

```
 README.md                                    |   7 +--
 dashboards/menu/item_sales_share_pie.sql     | 32 +++++++++++++
 dashboards/setup.py                          | 68 +++++++++++++++------------
 dashboards/tests/test_setup.py               | 18 +++-----
 docs/slides/img/dashboard-channel-branch.png | Bin 130413 -> 156671 bytes
 docs/slides/img/dashboard-menu.png           | Bin 121786 -> 123108 bytes
 docs/slides/img/dashboard-promo.png          | Bin 49982 -> 53411 bytes
 7 files changed, 79 insertions(+), 46 deletions(-)
```

This report is the eighth file; `git diff --stat main` includes it. The sales-overview and operations
PNGs came out byte-identical to the T09b ones, so they do not appear.

Not verified here: the pages at a window wider than the in-app browser used for the screenshots. The
pie labels, promo labels, table rows and settings above were read from the rendered page and the API.
