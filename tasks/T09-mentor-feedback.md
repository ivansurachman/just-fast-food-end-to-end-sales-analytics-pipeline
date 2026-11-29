# T09: mentor feedback on the dashboard (refund rate, percentage cards)

Branch: `task/T09-mentor-feedback` (from `main`). Two points from the mentor:

1. The refund rate card drops at the end of the range and the mentor reads it as an anomaly. Fix it by closing the range (exclude the days whose refunds have not all arrived yet).
2. Cards that show a percentage must be their own cards, not mixed with counts or amounts.

Only these two points. No new metrics, no new marts.

## Part A: diagnose the drop (evidence first)

Run against the live PostgreSQL marts and show the output:

- Daily refund rate for the last 14 order dates and for a middle stretch of 14 dates (numerator and denominator as defined in `docs/data-model.md` for M5, summed in SQL).
- The distribution of refund lag in days (order date to refund date) from `fact_order` or the bronze changes, and its cumulative share. `docs/data-profile.md` shows the profile of the 45-day dataset: lag 0 is about 25%, lag 1 about 30%, and the cumulative share reaches 100% at lag 8.
- State in the report whether the drop in the last days matches that cumulative share (the newest day has seen only part of its refunds). If it does not match, STOP and report; do not hide the drop.

## Part B: close the range for the refund rate

- The refund rate card (M5) gets a dynamic upper bound: `order_date <= (select max(order_date) from <mart>) - 9`. Nine days is the longest observed refund lag (8 days, `docs/pipeline-design.md` section 6) plus one day for the timestamp spill. Keep the existing lower bound.
- Title the card so the reader sees the rule, for example "Refund rate (closed days only)", and put one sentence in the card description: refunds arrive up to 8 days after the order, so the newest 9 days are left out.
- Other cards keep the newest days: the demo story "run a new day and see it" depends on them. Do not change them in this task.
- `README.md` and `docs/conclusion.md` currently say only the newest day is provisional. Correct that: late orders affect the newest day, refund-based measures stay incomplete for up to 9 days. Cite `docs/verification/T04-marts.md` (refund lag) and this task's report.

## Part C: percentage cards on their own (scale problem)

Why the mentor asked: a percentage is a ratio between 0.0 and 1.0. When it is drawn on the same card as a count or an amount in rupiah, its line or bars are a few pixels high next to values in the thousands or millions and cannot be read.

- List every dashboard card with its series and the typical magnitude of each series (count, rupiah, ratio). Show the table in the report.
- Rule: a card may hold several series only when their typical magnitudes are within about 10 times of each other. Any card that mixes a ratio series with a count or amount series is split so that **each ratio metric has its own card**. Candidates seen by name: cancellation rate (M3), refund rate (M5), channel contribution margin (M7), item gross margin (M13), discount rate by promo (M15), promo AOV lift (M16), branch reporting coverage (M17). Several ratio series with similar scale may share one card (for example the same rate by channel).
- Each ratio card is formatted as a percentage with one decimal (Metabase column setting `number_style: percent`, `decimals: 1` in `visualization_settings`), has a title that says it is a rate, and uses an automatic y axis range. Do not force a 0 to 1 axis: a rate that moves between 2% and 3% must be readable. Keep `sum(numerator) / sum(denominator)` in the SQL, as the data model requires, so Metabase does not average ratios.
- Update `dashboards/setup.py` and the SQL files in `dashboards/<page>/` so that the pages are rebuilt by the script, not edited by hand in the UI. The script must stay idempotent, and it must set the visualization settings through the API. Obsolete cards must not stay on the dashboards: remove or archive the replaced ones and show that no orphan card remains.
- Ivan looks at each ratio card in the browser after the change; the report states which cards he must check.
- The number of cards changes. Update every place that states it (`git grep -n "17 cards\|17 kartu\|17 of 17"`) and show the output before and after. Documents in `docs/verification/` that describe past runs stay as they are.

## Rules

- Load `lean-code` and `debug-protocol`. No `browser` skill: Ivan takes the screenshots.
- Marts and models do not change. If a card needs a column the mart does not have, STOP and report.
- Evidence in `docs/verification/T09-mentor-feedback.md`, with the model ID on the first line.

## Acceptance (evidence for each)

1. Part A output and the verdict on the cause.
2. The refund rate card returns only days older than 9 days relative to the newest order date, through the API; show the first and last date and the row count.
3. A table of every card with the magnitude of each series, proof that no card mixes a ratio with a count or an amount, and the `visualization_settings` JSON (percent, one decimal, automatic axis) of every ratio card read back from the API.
4. `setup.py` runs twice with the same result; the final summary line shows all cards returned rows and no failures; no orphan cards.
5. `ruff`, `mypy`, `pytest` clean; the card count updated everywhere it is stated.

## STOP

- The drop does not match the refund lag distribution.
- A card cannot be split with the existing mart columns.