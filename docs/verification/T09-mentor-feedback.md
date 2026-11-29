opencode-go/deepseek-v4.1-flash

# T09 verification: refund rate closed range and one card per rate

Task: `tasks/T09-mentor-feedback.md`. Branch `task/T09-mentor-feedback`. Date 2026-11-29.
No model or mart changed; the work is in `dashboards/` and the two living documents.

## Part A: why the refund rate card drops at the end

Refund lag, measured on the attached refunds in `fact_order` (order date to refund date, run in the
scheduler container against `jff.duckdb`):

```
lag refunds  share%   cum%                          lag refunds  share%   cum%
  0    1094    25.5   25.5                            5     153     3.6   94.5
  1    1304    30.3   55.8                            6      99     2.3   96.8
  2     785    18.3   74.1                            7      98     2.3   99.1
  3     463    10.8   84.8                            8      39     0.9  100.0
  4     263     6.1   90.9
```

4,298 refunds, 3,204 of them dated after their order. The profile matches `docs/data-profile.md`
(lag 0 about 25%, lag 1 about 30%, 100% by lag 8).

Daily refund rate from the mart (M5: refunded / (completed + refunded)), last 14 order dates:

```
2026-11-04  0.81   2026-11-09  0.67   2026-11-14  0.67
2026-11-05  0.83   2026-11-10  0.81   2026-11-15  0.56
2026-11-06  0.82   2026-11-11  0.82   2026-11-16  0.49
2026-11-07  0.74   2026-11-12  0.66   2026-11-17  0.16
2026-11-08  0.77   2026-11-13  0.72
```

Middle stretch 2026-10-20 .. 2026-11-02: min 0.66%, average 0.79%, max 0.93% over 14 days.

**Verdict: the drop is the missing tail of the refunds, not a data problem.** A complete day sits in
0.66–0.93%, and the last days hold exactly the share of refunds that can have arrived: 11-17 can only
see lag 0 (25.5% of its refunds → about 0.20% against a clean 0.79%), 11-16 lag 0–1 (55.8% → 0.44%,
seen 0.49), 11-15 lag 0–2 (74.1% → 0.59%, seen 0.56), 11-14 lag 0–3 (84.8% → 0.67%, seen 0.67),
11-13 lag 0–4 (90.9% → 0.72%, seen 0.72). No STOP: the pattern matches the cumulative share.

## Part B: the refund rate card closes its range

`dashboards/sales_overview/refund_rate.sql` now ends with:

```sql
where order_date >= date '2026-10-01'
  and order_date <= (select max(order_date) from mart_sales_day_branch_channel) - 9
```

Nine days is the longest observed lag (8) plus one for the timestamp spill. The card is titled
"Refund rate (closed days only)" and its description (read back from the API) is:

```
Refunds arrive up to 8 days after the order, so the newest 9 days are left out.
```

Every other card keeps the newest days, so "run a new day and see it" still works.

`README.md` and `docs/conclusion.md` now separate the two effects: late orders make the newest day
provisional for one run, while refund-based measures stay incomplete for up to nine days
(citing `docs/verification/T04-marts.md` and this report).

## Part C: one card per rate

Before: 17 cards, several of which put a ratio and a count or amount on one axis. After: 23 cards, one
per rate or per scale. Magnitudes measured on the live marts (peak absolute value per series):

| Card | Series and peak magnitude | Verdict |
|---|---|---|
| Net sales per day | net_sales 8.7e8 | one series |
| Completed orders | completed_orders 1.3e4 | one |
| Average order value | average_order_value 6.8e4 | one |
| Cancellation rate | cancellation_rate 0.038 | ratio alone |
| Refund rate (closed days only) | refund_rate 0.0095 | ratio alone |
| Orders by channel | orders 1.9e5 | one |
| Top 10 branches by net sales | net_sales 5.4e8 | one |
| Net sales by channel | net_sales 1.25e10 | one |
| Net sales share by channel | share 0.34 | ratio alone |
| Channel contribution margin | 1.25e10 / 4.9e9 / 1.4e9 / 7.6e9 | amounts, within 10x |
| Channel contribution margin % | contribution_margin_pct 0.61 | ratio alone |
| Net sales per branch-day | net_sales_per_branch_day 1.1e7 | ratio alone |
| Orders by hour and weekday | orders 1.6e4 per weekday line | one metric, weekday as breakout |
| Peak-hour load per branch | 14.4 / 33 | counts, within 10x |
| Branch reporting coverage | coverage 1.0 | ratio alone |
| Item quantity sold | quantity 2.0e5 | one |
| Item sales amount | line_amount 5.5e9 | one |
| Item sales share | share 0.15 | ratio alone |
| Item gross margin | 5.5e9 / 2.2e9 / 3.4e9 | amounts, within 10x |
| Item gross margin % | gross_margin_pct 1.0 | ratio alone |
| Discount rate by promo | discount_rate 0.24 | ratio alone |
| Promo AOV | 8.5e4 / 6.6e4 | amounts, within 10x |
| Promo AOV lift | aov_lift 0.29 | ratio alone |

**No card mixes a ratio with a count or an amount.** The 17-card set became 23 by splitting:
cancellation rate, refund rate, channel share, channel margin %, item share, item margin %, branch
coverage, item quantity (was mixed with amount and share in "Item sales mix"), promo AOV (was inside the
lift table). "Orders by hour and weekday" used to plot weekday_number and hour_local as series next to
orders; it now plots orders by hour with weekday as the breakout.

The SQL returns fractions (`sum(numerator) / nullif(sum(denominator), 0)`), which is what Metabase's
percent style expects. `visualization_settings` read back from the API for every ratio card:

```
Cancellation rate (45):            {"column_settings": {"[\"name\",\"cancellation_rate\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Refund rate (closed days only) (57): {"column_settings": {"[\"name\",\"refund_rate\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Net sales share by channel (58):   {"column_settings": {"[\"name\",\"share\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Channel contribution margin % (59): {"column_settings": {"[\"name\",\"contribution_margin_pct\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Branch reporting coverage (52):    {"column_settings": {"[\"name\",\"coverage\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Item sales share (62):             {"column_settings": {"[\"name\",\"share\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Item gross margin % (63):          {"column_settings": {"[\"name\",\"gross_margin_pct\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Discount rate by promo (55):       {"column_settings": {"[\"name\",\"discount_rate\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Promo AOV lift (56):               {"column_settings": {"[\"name\",\"aov_lift\"]": {"decimals": 1, "number_style": "percent"}}, "graph.y_axis.auto_range": true}
Orders by hour and weekday (50):   {"graph.dimensions": ["hour_local", "weekday"], "graph.metrics": ["orders"]}
```

`dashboards/setup.py` now sends `visualization_settings` on update **for the cards that define them**
(the rate cards), so the settings above are written by the script, not by hand; on every other card the
field is left out of the payload, so a chart customised in the UI keeps its settings. Replaced cards go in
`RETIRED` ("Refund rate", "Item sales mix") and are archived on every run.

## Acceptance

1. **Part A output and verdict** — the tables and the closing paragraph above; the drop matches the
   cumulative share, so the work continued.
2. **Refund card through the API** — `rows=39 first=2026-10-01 last=2026-11-08` (the newest order date is
   2026-11-17, and nine days back is 2026-11-08).
3. **Magnitude table, no ratio mixed with a count or amount, settings JSON** — the two tables above.
4. **`setup.py` idempotence and orphans** — run twice in a row, both ended with
   `23 cards checked, 23 returned rows, 0 failed`, and the second run neither re-created nor re-archived
   anything. Every dashboard shows exactly the spec ids (`ids match=True` for all five pages), and
   `retired names still visible in search: none`.
5. **Checks and card count** — below.

```
ruff check .            All checks passed!
ruff format --check .   67 files already formatted
mypy                    Success: no issues found in 24 source files
pytest -q               46 passed, 3 skipped
psql versus the API     23 cards, 0 mismatches
```

`git grep -n "17 cards\|17 kartu\|17 of 17"` before and after (outside `docs/verification/` and
`tasks/`, which record past runs and Ivan's specs):

```
before: README.md:49, :199, :217, :265; docs/conclusion.md:10, :24, :81; docs/slides/architecture.dot:31
after:  (no matches)
```

The screenshots in `docs/slides/img/` were retaken on 2026-11-29 with the in-app browser, at Ivan's
request (the task itself said he would take them): the five pages now show the 23-card layout, each page
captured in viewport slices and stitched. What the images show, checked by eye: the nine rate cards carry a
percent axis with one decimal (cancellation 0–4.0%, refund 0–1.0%, share 0–35%, margin 0–70%, coverage
0–100%, item share 0–15%, item margin 0–100%, discount 0–25%, lift −20%…30%), the lines sit in a readable
band instead of flat at the bottom, and "Orders by hour and weekday" draws one line per weekday. The window
is 1056 px wide, so a half-width table can still clip its last column (the channel contribution margin
table does).

## Review follow-up (2026-11-29)

The reviewer accepted both mentor points and found three documentation inconsistencies, all closed here:

| Finding | Fix |
|---|---|
| README said the fixed date filter is "in all of them", contradicting the 21-of-23 line below it | the sentence now says 21 of them filter and names the two that do not |
| "the two channel and branch totals" could be read as the Channel and branch page | the cards are named: "Orders by channel" and "Top 10 branches by net sales" |
| The `ensure_card` docstring still promised that a display setting changed in the UI is kept, while the payload overwrote `visualization_settings` | settings are now sent only for cards that define them (the rate cards); the docstring says so, and a test asserts that a plain card's payload has no `visualization_settings` |

## Cards Ivan must look at in the browser

The nine rate cards, in this order: Cancellation rate, Refund rate (closed days only), Net sales share by
channel, Channel contribution margin %, Branch reporting coverage, Item sales share, Item gross margin %,
Discount rate by promo, Promo AOV lift. Each should show a readable curve or bar with the axis following
the values, and the tooltip should read like "3.4%", not "0.034". "Orders by hour and weekday" also
changed shape (one line per weekday).

## Notes

- No mart, model or DAG changed; every number comes from the existing marts.
- The refund rate now ends at 2026-11-08 for this dataset; when a new day is loaded, the bound moves with
  `max(order_date)`.
- The screenshots taken on 2026-11-29 show the nine rate cards rendering with the settings applied (percent
  axis with one decimal, values inside the band). Ivan still has the final look.
