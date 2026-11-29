opencode-go/deepseek-v4.1-flash

# T09b verification: dashboard fixes after review

Task: Ivan's follow-up to T09 (nine items, no task file). Branch `task/T09b-dashboard-fixes` from
`main` at `780e3cf`. Date 2026-11-29. No mart, dbt model, DAG or pipeline SQL changed; the work is in
`dashboards/`, the five dashboard screenshots and the README note. The two mentor points of T09 stay
as they were.

## 1. Item gross margin excludes the UNKNOWN menu item

The mart keeps the row, because the revenue is real; only the two margin cards drop it, because the
generator's `unknown_menu_rate` defect gives that member no unit cost (`line_cogs = 0`), so its margin
is always 100%.

Before, in the mart (`mart_item_day`, window from 2026-10-01, 22 rows; the last row is the artefact):

```
 menu_item_key | quantity | line_amount | line_cogs | gross_margin | gm_pct
 ...
 UNKNOWN       |     1587 |    37235000 |         0 |     37235000 |  100.0
```

After, the card query (`dashboards/menu/item_gross_margin.sql`) returns 21 rows, first `MI-001`, last
`MI-202`; `UNKNOWN` is absent. The API run agrees: `rows=21 UNKNOWN in keys=False`. The percentage card
has the same `where menu_item_key <> 'UNKNOWN'` and also returns 21 rows.

Card descriptions (stored in Metabase):

- Item gross margin: "The UNKNOWN menu item is excluded: it has revenue but no cost of goods, so its
  100% margin is an artefact."
- Item gross margin %: "UNKNOWN is excluded: it has no cost of goods, so its 100% margin is an
  artefact."

## 2. Average orders by hour and weekday

The card now plots the average per occurrence of each weekday, not the sum over the window, so
Wednesday (6 dates) is not compared against the seven-date weekdays.

Formula in `dashboards/operations/orders_by_hour.sql`:
`sum(total_orders) / count(distinct order_date)` for the weekday, grouped by weekday and hour.

Dates per weekday in the window (`select ... count(distinct order_date) from mart_hourly`):

```
Mon 7   Tue 7   Wed 6   Thu 7   Fri 7   Sat 7   Sun 7      (48 dates)
```

Arithmetic check at 12:00, from the mart:

```
 weekday | total_at_12 | dates | average_at_12
 Wed     |        9773 |     6 |        1628.8
 Thu     |       11817 |     7 |        1688.1
 Sat     |       10363 |     7 |        1480.4
```

The card returns 91 rows (13 hours x 7 weekdays); the API sample at 12:00 is
`[Mon 1584.0], [Tue 1624.1], [Wed 1628.8]`, matching the division above. Title:
**Average orders by hour and weekday**. The old name is in `RETIRED` and archived (section 8), so
the rename left no second card. Description: "Total orders divided by the number of dates of that
weekday in the window (7, or 6 for Wednesday), so the weekdays share one scale."

## 3. Average order value: diagnosis only

The step is **2026-10-14 to 2026-10-15** (+5.9%), inside the ten dates 2026-10-09 .. 2026-10-18. The
card SQL is untouched; only a sentence went into its description.

AOV per day, per channel and per promo presence (`mart_sales_day_branch_channel` and
`mart_promo_day`). The table is the output of this query (psql, database `analytics`):

```sql
with sales as (
    select
        order_date,
        round(sum(net_amount)::numeric / nullif(sum(completed_orders), 0)) as all_channels,
        round(sum(net_amount) filter (where channel_key = 'offline_dine_in')::numeric
              / nullif(sum(completed_orders) filter (where channel_key = 'offline_dine_in'), 0))
            as dine_in,
        round(sum(net_amount) filter (where channel_key = 'offline_takeaway')::numeric
              / nullif(sum(completed_orders) filter (where channel_key = 'offline_takeaway'), 0))
            as takeaway,
        round(sum(net_amount) filter (where channel_key = 'grabfood')::numeric
              / nullif(sum(completed_orders) filter (where channel_key = 'grabfood'), 0)) as grabfood,
        round(sum(net_amount) filter (where channel_key = 'gofood')::numeric
              / nullif(sum(completed_orders) filter (where channel_key = 'gofood'), 0)) as gofood,
        round(sum(net_amount) filter (where channel_key = 'shopeefood')::numeric
              / nullif(sum(completed_orders) filter (where channel_key = 'shopeefood'), 0)) as shopeefood
    from mart_sales_day_branch_channel
    where order_date between date '2026-10-09' and date '2026-10-18'
    group by 1
), promo as (
    select
        order_date,
        round(sum(net_amount) filter (where promo_key = 'NONE')::numeric
              / nullif(sum(order_count) filter (where promo_key = 'NONE'), 0)) as no_promo,
        round(sum(net_amount) filter (where promo_key <> 'NONE')::numeric
              / nullif(sum(order_count) filter (where promo_key <> 'NONE'), 0)) as with_promo,
        round(100.0 * sum(order_count) filter (where promo_key = 'PRM-06')
              / nullif(sum(order_count), 0), 1) as prm06_share
    from mart_promo_day
    where order_date between date '2026-10-09' and date '2026-10-18'
    group by 1
)
select s.order_date, s.all_channels, s.dine_in, s.takeaway, s.grabfood, s.gofood, s.shopeefood,
       p.no_promo, p.with_promo, p.prm06_share
from sales as s
join promo as p using (order_date)
order by 1
```

| date | all | dine-in | takeaway | grabfood | gofood | shopeefood | no promo | with promo | PRM-06 share |
|---|---|---|---|---|---|---|---|---|---|
| 10-09 | 64192 | 65024 | 64888 | 63012 | 64042 | 62807 | 62171 | 68579 | 18.9% |
| 10-10 | 63866 | 64437 | 64636 | 62977 | 63523 | 62976 | 61267 | 68252 | 16.7% |
| 10-11 | 63724 | 64765 | 64152 | 62204 | 63807 | 62330 | 60676 | 68977 | 16.3% |
| 10-12 | 64006 | 65485 | 66163 | 61439 | 63203 | 61804 | 62045 | 68216 | 18.3% |
| 10-13 | 63890 | 65121 | 64115 | 62952 | 63317 | 62433 | 61684 | 68536 | 18.3% |
| 10-14 | 63825 | 63712 | 65513 | 62318 | 64411 | 63116 | 62134 | 67431 | 18.7% |
| 10-15 | 67601 | 69048 | 69139 | 64647 | 68096 | 64974 | 67196 | 70250 | - |
| 10-16 | 67603 | 69651 | 69784 | 64745 | 66143 | 65287 | 67203 | 70293 | - |
| 10-17 | 67259 | 68361 | 68540 | 65208 | 67226 | 65431 | 66612 | 69765 | - |
| 10-18 | 66889 | 67553 | 67730 | 65307 | 66879 | 66196 | 65865 | 70836 | - |

Same weekday before and after (Thursday), and where the money went:

```
               AOV   gross/order  discount/order  PRM-06 orders
2026-10-08   63267         68617            5350              -    (Thursday, promo active)
2026-10-14   63825         69146            5321          18.7%    (last promo day)
2026-10-15   67601         69024            1422              0%    (first day after)
change       +3776          -122           -3899
```

The per-order columns in that block come from:

```sql
select
    order_date,
    round(sum(net_amount)::numeric / nullif(sum(completed_orders), 0)) as aov,
    round(sum(gross_amount)::numeric / nullif(sum(completed_orders), 0)) as gross_per_order,
    round(sum(discount_amount)::numeric / nullif(sum(completed_orders), 0)) as discount_per_order
from mart_sales_day_branch_channel
where order_date between date '2026-10-08' and date '2026-10-16'
group by 1
order by 1
```

and the PRM-06 share is `sum(order_count) filter (where promo_key = 'PRM-06')` over
`sum(order_count)` on `mart_promo_day` for the same dates.

Gross per order is flat (69,146 to 69,024); the whole step is the discount that disappears. On the
last promo day PRM-06 carried 18.7% of orders at 20,935 discount each, which is 3,915 per order across
all orders, close to the 3,899 drop in discount per order.

What changed in the generator: `generator/src/jff_gen/default_config.yaml:81`

```
- {promo_id: PRM-06, promo_name: Gebyar Ulang Tahun 25%, discount_type: percent, discount_value: 25,
   min_order_amount: 50000, max_discount_amount: 30000, valid_from: 2026-10-01,
   valid_to: 2026-10-14, channels: [all five], weekdays: [], use_probability: 0.35}
```

and `generator/src/jff_gen/baskets.py:58` applies a promo only when
`promo.valid_from <= day <= promo.valid_to`. The other five promos run 2026-01-01 to 2026-12-31, and
menu items carry prices but no validity dates, so the only dated change near the step is PRM-06
expiring. The jump is therefore on 15 Oct, not on 9-10 Oct: the promotion *starts* on 1 Oct, the
window's first day, so only its end is visible as a step.

**Verdict: explained — the birthday promotion ended, not a price or traffic change.** Card description
now says: "The step on 15 Oct is the birthday promotion (25% off, 2026-10-01 to 2026-10-14) ending:
discount per order fell from about Rp 5.3k to Rp 1.4k while gross per order stayed flat."

## 4. Branch reporting coverage starts the y axis at 90%

Stored settings on the card (via `percent_settings("coverage", y_min=0.9, y_max=1.0)`):

```
{"column_settings": {"[\"name\",\"coverage\"]": {"decimals": 1, "number_style": "percent"}},
 "graph.y_axis.auto_range": false, "graph.y_axis.max": 1.0, "graph.y_axis.min": 0.9}
```

Daily coverage over the 48 days ranges from **98.3%** (118 of 120 expected branch-days) to **100%**, so
the 90% floor leaves room for a gap and the line is not glued to the top of a 0-100% band:

```
with daily as (
    select order_date,
        count(*) filter (where is_expected) as expected_branch_days,
        count(*) filter (where is_expected and orders_received > 0) as received_branch_days
    from mart_branch_coverage
    where order_date >= date '2026-10-01'
    group by order_date
)
select min(received_branch_days), max(received_branch_days),
       min(expected_branch_days), max(expected_branch_days), count(*)
from daily;

 min_received | max_received | min_expected | max_expected | days
--------------+--------------+--------------+--------------+------
          118 |          120 |          120 |          120 |   48
```

Description:
"The y axis starts at 90%: one missing branch-day out of 120 is a gap of less than one point." The
rendered axis is Ivan's browser check; the stored settings are what the script owns.

## 5. Net sales per branch-day and the margin table

`net_sales_per_branch_day.sql` returns 20 rows: `top 10` (best first) then `bottom 10` (worst first),
with `round(...)::bigint`, so no decimals (the API returns 0 float values). First row
`top 10, branch 42, 11322000`; last row `bottom 10, branch 69, 3892425`.

`Channel contribution margin` now spans the full row (`size_x = 24`), so the `contribution_margin`
column that the half-width table used to clip is inside the card. Its percentage bar moved to the row
below, and later beside the share pie when the pie took its place; the branch-day table is full width
at the bottom (layout in section 7).

## 6. Rupiah units and currency labels

The first attempt set `number_style: "compact"` on the four rupiah axes. The API stored it, but the
browser rendered `1,000,000,000` and `70,000`: Metabase v0.65 has no Compact number style (its
formatting documentation lists Normal, Percent, Scientific and Currency,
`metabase.com/docs/latest/data-modeling/formatting`; the chart's "Auto formatting" compact option
applies only to data labels), so the column fell back to the full number. The screenshots caught it.

The supported route is to scale the column, append the unit and mark the value as currency. Stored
settings after the fix:

```
Net sales per day      net_sales            scale 1e-9, suffix " B", decimals 2
Average order value    average_order_value  scale 1e-3, suffix " k", decimals 1
Net sales by channel   net_sales            scale 1e-9, suffix " B", decimals 2
Item sales amount      line_amount          scale 1e-9, suffix " B", decimals 2
   each with number_style "currency", currency "IDR", currency_style "symbol"
```

Axis labels read back from the page DOM:

```
Net sales per day      Rp 0.00 B   Rp 0.20 B   ...   Rp 1.00 B
Average order value    Rp 0.0 k    Rp 10.0 k   ...   Rp 70.0 k
Net sales by channel   Rp 0.00 B   Rp 2.00 B   ...   Rp 14.00 B
Item sales amount      Rp 0.00 B   Rp 1.00 B   ...   Rp 6.00 B
```

Rupiah tables put the unit in the heading once (`currency_in_header`, `decimals: 0`) and keep whole
rupiah in the cells. Headers read back from the DOM:

```
Top 10 branches           net_sales (Rp)
Channel contribution      net_sales (Rp), cogs_amount (Rp), commission_amount (Rp),
                          contribution_margin (Rp)
Net sales per branch-day  net_sales_per_branch_day (Rp)
Item gross margin         line_amount (Rp), line_cogs (Rp), gross_margin (Rp)
Promo AOV                 aov (Rp), aov_without_promo (Rp)
```

`Promo AOV` therefore shows 84,905, not 84,905.33. Cards that do not define settings still receive no
`visualization_settings` key on update (the T09 payload rule), so a chart customised in the UI keeps
its settings.

## 7. Table heights and the dangling cards

Stored layout (read back from `/api/dashboard/{id}`):

```
Sales overview      Net sales per day                0, 0  x24 y6
                    Completed orders                 6, 0  x12 y6
                    Average order value              6,12  x12 y6
                    Cancellation rate               12, 0  x12 y6
                    Refund rate (closed days only)  12,12  x12 y6
                    Orders by channel               18, 0  x12 y6
                    Top 10 branches by net sales    18,12  x12 y11
Channel and branch  Net sales by channel              0, 0  x12 y6
                    Net sales share by channel        0,12  x12 y6
                    Net sales share by channel (pie)  6, 0  x12 y6
                    Channel contribution margin %     6,12  x12 y6
                    Channel contribution margin      12, 0  x24 y7
                    Net sales per branch-day         19, 0  x24 y12
Operations          Average orders by hour/weekday    0, 0  x24 y6
                    Peak-hour load per branch         6, 0  x12 y11
                    Branch reporting coverage         6,12  x12 y6
Menu                Item quantity sold                0, 0  x12 y6
                    Item sales amount                 0,12  x12 y6
                    Item sales share                  6, 0  x12 y6
                    Item sales share (pie)           6,12  x12 y6
                    Item gross margin                12, 0  x24 y11
                    Item gross margin %              23, 0  x24 y6
Promo               Discount rate by promo            0, 0  x12 y6
                    Promo AOV                         0,12  x12 y9
                    Promo AOV lift                    9, 0  x24 y6
```

Every table with ten or more rows is 11 units tall (branch-day, 20 rows, is 12), against the 6-unit
default. The browser confirms it: the top-10 table shows all ten rows (42 down to 22), the peak-hour
and item-margin tables show ten or more, and the branch-day table shows twelve before its "20 rows"
footer. The two small tables were raised just enough to show every row: the margin table 7 units for
five rows, Promo AOV 9 units for six. The two cards that used to hang alone on the last row (Menu
"Item gross margin %", Promo "Promo AOV lift") are now full page width (`x24`), and the bar that
shared the margin table's row moved beside the branch-day table, so no half-width card sits alone.
The two share pies sit in the layout without overlap: the channel pie beside the margin %, the menu
pie beside the item sales share bar, with the full-width item margin table below them.

## 8. Rebuild, idempotence, no orphan

`python dashboards/setup.py`, the first T09b run (the rename):

```
INFO card Average orders by hour and weekday created (id 65)
INFO card Orders by hour and weekday archived (id 50)
archived 1 replaced card(s): Orders by hour and weekday
23 cards checked, 23 returned rows, 0 failed, 0 orphan
```

The same command was run again after the currency change and after the pie cards. The final two runs
on the 25-card layout:

```
25 cards checked, 25 returned rows, 0 failed, 0 orphan
```

```
25 cards checked, 25 returned rows, 0 failed, 0 orphan
```

The rename and archive above did not repeat. After the runs, the search index holds **25 active
cards** in the analytics database and the old name `Orders by hour and weekday` is gone. The summary's
orphan count is computed against `PAGES` and `RETIRED` (cards in the analytics database that neither
explains), so the zero is not just a count of failures.

Every card's row count through the API equals the count of its `.sql` file run in `psql` (25 of 25),
in the same run that read the layout above. The two pie cards reuse the share SQL that T09
reconciled; their API rows (5 and 22) are the counts those files return in psql. The nine-item work
kept 23 cards; the pie addendum took the branch to 25. The living documents say 25 (`README.md:49`,
`README.md:199`, `docs/conclusion.md:10`, `docs/conclusion.md:24`, `docs/slides/architecture.dot:31`,
`docs/slides/architecture.svg:151`), and
"17 cards" survives only in `docs/verification/T06-p1.md`, `docs/verification/T08-docs.md`,
`docs/verification/T09-mentor-feedback.md` and `tasks/`, which describe past runs and stay as they are.

## 9. Screenshots

Ivan asked for them in the end (the task had left them to him), so they were taken with the in-app
browser on 2026-11-29: one full-page shot per page, no stitching. The dashboard's inner scroll
container is expanded to its content height, tooltips are hidden, and the cards are allowed to settle
before the capture. Files and sizes:

```
docs/slides/img/dashboard-sales-overview.png   1062x1519
docs/slides/img/dashboard-channel-branch.png   1062x1611
docs/slides/img/dashboard-operations.png       1062x967
docs/slides/img/dashboard-menu.png             1062x1519
docs/slides/img/dashboard-promo.png            1077x886
```

They show the Rp labels from section 6, the ten-row tables from section 7, the share pies from
section 10, the coverage axis at 90-100%, and the complete five- and six-row small tables. The window
is 1062 px wide, so a half-width table is tight but no column is cut at this width; a wider browser
gives the same layout with more room. The channel and menu shots were retaken after the pie cards;
the other three did not change.

## 10. Pie versions of the share cards

Ivan asked for a pie version of every card whose metric is a share or a proportion. Two cards carry
such a metric; the margin percentages, rates and lifts are ratios of a part to its own denominator,
not compositions, so they stay bars.

| New card | SQL | Rows | Pie settings |
|---|---|---|---|
| Net sales share by channel (pie) | `net_sales_share_by_channel.sql` | 5 | `pie.dimension=channel_key`, `pie.metric=share` |
| Item sales share (pie) | `item_sales_share.sql` | 22 | same, plus `pie.slice_threshold=2` |

Both reuse the SQL of the bar card, so the share cannot drift between the two views. The helper
`share_pie_settings` in `setup.py` names the dimension and the metric, turns the total off (a share
total of 100% is noise) and sets `pie.percent_visibility` to `legend` with one decimal; the rendered
legend showed the names only, so that setting is stored but its visible effect is not verified (the
same class of gap as the compact style in section 6). The menu pie groups slices below 2% into one
slice, which the legend shows as "3 more". Browser check: the channel card is a five-slice donut with
a legend of the five channels; the menu card shows eight named items plus "3 more". The card count
goes from 23 to 25; section 8 records the runs and the documents updated, section 7 the layout.

## Review follow-up (2026-11-29)

The reviewer accepted the four focus points (margin without UNKNOWN, average per weekday, no averaged
ratio, AOV description matches the diagnosis) and raised two nits:

- The 98.3% coverage figure had no quoted query; section 4 now carries the query and its output
  (118 of 120 expected branch-days).
- Two cards from T09 ("Orders by channel", "Top 10 branches by net sales") sum every loaded day, so
  the 2026-09-30 late-arrival partition is included. This is the documented exception in the README
  ("23 of the 25 cards carry a fixed date"), and the Metabase date parameter that would fix it is on
  `docs/later.md`; it is outside T09b's nine items, so the cards stay as they are.

The screenshots then found two things the API could not see: `number_style: "compact"` was ignored
(the axis showed 1,000,000,000) and a 9-unit table showed eight rows. Section 6 now scales the value
and marks it as IDR, section 7 uses 11/12 units, and the browser read-back confirms both. Ivan also
asked for currency information, which is now on every rupiah axis and table header (section 6), and
then for pie versions of the share cards, which section 10 adds.

## Checks

```
python -m ruff check .           All checks passed!
python -m ruff format --check .  67 files already formatted
python -m mypy                    Success: no issues found in 24 source files
python -m pytest -q              52 passed, 3 skipped in 2.58s
```

The three skips are the SeaweedFS cases (no S3 credentials exported). The generator was not touched,
so its test suite was not run for this task.

## Diff

```
 README.md                                          |  18 +-
 dashboards/channel_branch/net_sales_per_branch_day.sql |  47 ++++-
 dashboards/menu/item_gross_margin.sql              |   3 +
 dashboards/menu/item_gross_margin_pct.sql          |   3 +
 dashboards/operations/orders_by_hour.sql           |  34 ++-
 dashboards/setup.py                                | 270 ++++++++++++++++++--
 dashboards/tests/test_setup.py                     |  74 +++++-
 docs/conclusion.md                                 |   6 +-
 docs/slides/architecture.dot                       |   2 +-
 docs/slides/architecture.png                       | Bin 198968 -> 198752 bytes
 docs/slides/architecture.svg                       |   2 +-
 docs/slides/img/dashboard-channel-branch.png       | Bin 66882 -> 130413 bytes
 docs/slides/img/dashboard-menu.png                 | Bin 60028 -> 121786 bytes
 docs/slides/img/dashboard-operations.png           | Bin 73298 -> 91471 bytes
 docs/slides/img/dashboard-promo.png                | Bin 37265 -> 49982 bytes
 docs/slides/img/dashboard-sales-overview.png       | Bin 90311 -> 134488 bytes
 16 files changed, 403 insertions(+), 56 deletions(-)
```

This report is the seventeenth file; `git diff --stat main` includes it.

Not verified here: the pages at a window wider than the 1062 px used for the screenshots, where a
half-width table simply gets more room. Everything the script owns — SQL, descriptions, settings and
layout — was read back from the API, and the axes, headers and row counts were read back from the
rendered page.
